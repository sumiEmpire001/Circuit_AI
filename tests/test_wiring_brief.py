import re
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest
from fastapi.testclient import TestClient
from app.main import app

PROMPT = (Path(__file__).parent/'fixtures'/'esp32_wiring.txt').read_text()
client = TestClient(app)

EXPECTED = {
    'P3V3':'A1.J2_1 U1.+ U6.VCC U7.+ U8.1 R7.1 U9.LV',
    'EXT5V':'PS1.+ U2.VCC U3.VCC U4.VCC U5.VCC K1.VCC U9.HV DS1.VCC',
    'GND':'A1.J2_14 PS1.- U1.- U2.GND R2.2 U3.GND R4.2 U4.GND R6.2 U5.GND U6.GND U7.G U8.4 PS2.- M1.GND K1.GND PS3.- Q1.S R9.2 U9.GND DS1.GND',
    'GPIO34':'A1.J2_5 U1.S', 'GPIO27':'A1.J2_11 U2.OUT',
    'GPIO36':'A1.J2_3 R1.2 R2.1', 'U3_ECHO_RAW':'U3.ECHO R1.1',
    'GPIO25':'A1.J2_9 U3.TRIG', 'GPIO39':'A1.J2_4 R3.2 R4.1',
    'U4_ECHO_RAW':'U4.ECHO R3.1', 'GPIO26':'A1.J2_10 U4.TRIG',
    'GPIO35':'A1.J2_6 R5.2 R6.1', 'U5_AO_RAW':'U5.AO R5.1',
    'GPIO18':'A1.J3_9 U6.DO', 'GPIO19':'A1.J3_8 U7.D0', 'GPIO4':'A1.J3_13 U8.2 R7.2',
    'SERVO_V':'PS2.+ M1.VCC', 'GPIO23':'A1.J3_2 M1.SIG',
    'BAT_PLUS':'BT1.+ K1.COM', 'LAMP_PLUS':'K1.NO L1.1', 'BAT_MINUS':'BT1.- L1.2',
    'GPIO32':'A1.J2_7 K1.IN', 'GPIO33':'A1.J2_8 R8.1',
    'BUZ_GATE':'R8.2 R9.1 Q1.G', 'BUZ_SWITCH':'BZ1.- Q1.D D1.A',
    'BUZ_V':'PS3.+ BZ1.+ D1.K', 'GPIO21':'A1.J3_6 U9.LV1', 'I2C_SDA_5V':'U9.HV1 DS1.SDA',
    'GPIO22':'A1.J3_3 U9.LV2', 'I2C_SCL_5V':'U9.HV2 DS1.SCL',
}

# Header positions independently transcribed for the remappable control lines.
TRIGGER = {13:'J2_15',14:'J2_12',16:'J3_12',17:'J3_11',25:'J2_9',26:'J2_10'}
SERVO = {13:'J2_15',14:'J2_12',16:'J3_12',17:'J3_11',23:'J3_2',25:'J2_9',26:'J2_10'}
TRIALS = [(first,second,servo) for first in TRIGGER for second in TRIGGER for servo in SERVO
          if len({first,second,servo})==3][:100]


def test_exact_user_brief_with_svg_and_table():
    response = client.post('/v2/draft',json={'prompt':PROMPT})
    assert response.status_code==200, response.text[:500]
    data=response.json()
    expected={name:set(pins.split()) for name,pins in EXPECTED.items()}
    assert {net['name']:set(net['pins']) for net in data['design']['nets']}==expected
    assert not data['validation']['errors']
    assert len(data['connection_table'])==len(expected)
    svg=ET.fromstring(data['image']['svg'])
    assert {e.get('data-pin'):e.get('data-net') for e in svg.iter() if e.get('data-pin')}=={
        p:net for net,pins in expected.items() for p in pins}
    open_pins={e.get('data-no-connect') for e in svg.iter() if e.get('data-no-connect')}
    assert {'A1.J2_19','U5.DO','U6.AO','U7.A0','U8.3','K1.NC'}<=open_pins
    values={c['ref']:c['value'] for c in data['design']['components']}
    assert [values[f'R{i}'] for i in range(1,8)]==['10 kohm','15 kohm']*3+['10 kohm']
    junctions={e.get('data-junction-net') for e in svg.iter() if e.get('data-junction-net')}
    assert {'GPIO36','GPIO39','GPIO35','BUZ_GATE'}<=junctions
    assert set(data['routing_audit']['verified_nets'])==expected.keys()
    assert len(data['routed_nets'])==12
    assert not data['routing_audit']['interrupted_nets']
    assert client.post('/v2/render',json={'design':data['design']}).json()['connection_table']==data['connection_table']


@pytest.mark.parametrize('first,second,servo',TRIALS)
def test_remappable_power_sensor_lcd_and_output_briefs(first,second,servo):
    prompt = re.sub(r'GPIO(25|26|23)\b',lambda m:f'GPIO{dict(zip(("25","26","23"),(first,second,servo)))[m[1]]}',PROMPT)
    prompt = prompt.replace('through USB','via USB').replace('kΩ','kohm').replace('→','->')
    response=client.post('/v2/draft',json={'prompt':prompt})
    assert response.status_code==200, response.text[:500]
    data=response.json()
    netlist={n['name']:set(n['pins']) for n in data['design']['nets']}
    assert not data['validation']['errors']
    assert {n.get('data-net') for n in ET.fromstring(data['image']['svg']).iter() if n.get('data-pin')}==netlist.keys()
    expected={n:set(pins.split()) for n,pins in EXPECTED.items() if n not in {'GPIO25','GPIO26','GPIO23'}}
    expected.update({f'GPIO{first}':{f'A1.{TRIGGER[first]}','U3.TRIG'},
                     f'GPIO{second}':{f'A1.{TRIGGER[second]}','U4.TRIG'},
                     f'GPIO{servo}':{f'A1.{SERVO[servo]}','M1.SIG'}})
    assert netlist==expected


@pytest.mark.parametrize('unsafe',[
    PROMPT.replace('TRIG to GPIO26','TRIG to GPIO25'),
    PROMPT.replace('TRIG to GPIO26','TRIG to GPIO34'),
    PROMPT.replace('15 kΩ resistor from the GPIO36','56 kΩ resistor from the GPIO36'),
    PROMPT.replace('Leave DO unconnected.','Connect AO directly to GPIO16.'),
    PROMPT.replace('HV1 → LCD SDA','HV2 → LCD SDA'),
    PROMPT.replace('Exclude the household AC socket and lamp.','Connect external 5 V to ESP32 VIN/5V.'),
])
def test_rejects_conflicting_or_unsafe_instructions(unsafe):
    result=client.post('/v2/draft',json={'prompt':unsafe})
    assert result.status_code==422,result.text[:200]


def test_composed_brief_with_unseen_module_headings():
    prompt = PROMPT.replace('Upper HC-SR04:', 'Rear distance module (HC-SR04):')
    prompt = prompt.replace('HC-SR501 PIR motion sensor:', 'PIR occupancy module (HC SR501):')
    prompt = prompt.replace('Bare four-pin DHT22:', 'DHT22 bare humidity probe:')
    response = client.post('/v2/draft',json={'prompt':prompt})
    assert response.status_code==200
    assert {n['name']:set(n['pins']) for n in response.json()['design']['nets']}=={
        n:set(pins.split()) for n,pins in EXPECTED.items()}


@pytest.mark.parametrize('heading',['HC-SR05 distance module','DHT22 three-pin breakout',
                                   'HC-SR04 or HC-SR501'])
def test_rejects_unknown_or_ambiguous_module_heading(heading):
    response = client.post('/v2/draft',json={'prompt':PROMPT.replace('Upper HC-SR04:',heading+':')})
    assert response.status_code==422


def test_independent_wiring_auditor_rejects_tampering():
    from app.wiring_audit import verify_wiring
    response=client.post('/v2/draft',json={'prompt':PROMPT})
    svg=response.json()['image']['svg']
    expected={net:pins.split() for net,pins in EXPECTED.items()}
    assert verify_wiring(svg,expected)['passed']
    assert not verify_wiring(svg.replace('data-terminal-net="GPIO36"', 'data-terminal-net="GPIO39"',1),expected)['passed']
    assert not verify_wiring(svg.replace('data-pin="R1.1"', 'data-pin="R2.1"',1),expected)['passed']
    assert not verify_wiring(svg.replace('data-junction-net="GPIO36"', '',1),expected)['passed']
    without_raw=re.sub(r'<path [^>]*data-route-net="U3_ECHO_RAW"[^>]*/>', '', svg)
    assert not verify_wiring(without_raw,expected)['passed']

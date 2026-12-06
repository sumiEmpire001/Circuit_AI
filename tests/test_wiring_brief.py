import json
import re
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest
from fastapi.testclient import TestClient
from app.main import app

PROMPT = (Path(__file__).parent/'fixtures'/'esp32_wiring.txt').read_text()
client = TestClient(app)

EXPECTED = json.loads((Path(__file__).parent/'fixtures'/'esp32_wiring_nets.json').read_text())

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
    assert sum('data-terminal-net' in element.attrib for element in svg.iter()) <= 64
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

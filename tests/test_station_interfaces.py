"""Independent reference positions and safety boundaries for Studio."""
from xml.etree import ElementTree as ET

import pytest
from fastapi.testclient import TestClient

from app.catalog import CATALOG
from app.main import app
from app.circuitlm import draft_local

client = TestClient(app)


def test_header_sequences():
    nano = CATALOG['arduino_nano_classic']['header_numbers']
    sequence = 'D1 D0 RESET GND D2 D3 D4 D5 D6 D7 D8 D9 D10 D11 D12 D13 3V3 AREF A0 A1 A2 A3 A4 A5 A6 A7 5V RESET2 GND2 VIN'
    assert nano=={p:str(i) for i,p in enumerate(sequence.split(),1)}
    labels = CATALOG['esp32_devkitc_v4']['pin_labels']
    for row,marks in {
        'J2':'3V3 EN VP VN GPIO34 GPIO35 GPIO32 GPIO33 GPIO25 GPIO26 GPIO27 GPIO14 GPIO12 GND GPIO13 D2 D3 CMD 5V',
        'J3':'GND GPIO23 GPIO22 TX RX GPIO21 GND GPIO19 GPIO18 GPIO5 GPIO17 GPIO16 GPIO4 GPIO0 GPIO2 GPIO15 D1 D0 CLK',
    }.items():
        assert len(labels)==38
        for n,pin in enumerate(marks.split(),1):
            assert labels[f'{row}_{n}'].split()[:2]==[f'{row}.{n}',pin]
    assert CATALOG['hc_sr04']['connector_positions']=={'VCC':1,'TRIG':2,'ECHO':3,'GND':4}
    assert CATALOG['dht22_bare']['pin_labels']=={'1':'VCC','2':'DATA','3':'NC','4':'GND'}


def test_public_forms_never_collect_a_server_key(monkeypatch):
    monkeypatch.setenv('CIRCUIT_API_KEY','local-example-only')
    for path in ['/','/simple','/studio']:
        page=client.get(path)
        assert page.status_code==200
        for token in ('api key','x-api-key','local-example-only','type="password"'):
            assert token not in page.text.lower()
    assert client.post('/v2/draft',json={'prompt':'Arduino Nano and LM35DZ'}).status_code==401


@pytest.mark.parametrize('text',[
    'Arduino Uno R3 plus KS0048 on A7',
    'Arduino Uno R3 with KS0061 and KS0048 on A4',
    'Arduino Uno R3 with LM35DT and KS0061 and I2C 16x2 LCD',
    'Arduino Uno R3 with KS0349 active buzzer and bare buzzer',
    'Arduino Uno R3 with HC-SR04 TRIG D6 ECHO D7 and KS0349 active buzzer on D7',
    'Arduino Nano, D4 reads KS0349 active buzzer',
    'Arduino Nano, A2 drives LM35DZ',
    'Arduino Nano, KS0048 and KS0349 active buzzer. Beep when hot.',
    'Nano 33 BLE plus KS0048 and KS0061',
    'Arduino Uno R3 plus KS0048 and unidentified sensor',
])
def test_invalid_station_requests_fail_closed(text):
    with pytest.raises(ValueError):
        draft_local(text)


def test_board_pin_reordering_keeps_physical_identity():
    result = client.post('/v2/draft',json={'prompt':'Arduino Uno R3 with HC-SR04 TRIG D9 ECHO D4 and KS0061'}).json()
    assert result['routing_audit']['undotted_crossings']==0
    rows = [r['terminals'] for r in result['connection_table']]
    assert ['U1 D9','S1 TRIG (position 2)'] in rows
    assert ['U1 D4','S1 ECHO (position 3)'] in rows
    assert ['U1 A4 SDA','LCD1 SDA'] in rows
    assert ['U1 A5 SCL','LCD1 SCL'] in rows
    data=client.post('/v2/render',json={'design':result['design'],'illustrations':False}).json()
    assert data['connection_table']==result['connection_table']
    assert 'data-hardware-art' in result['image']['svg']
    assert 'data-hardware-art' not in data['image']['svg']
    assert data['routing_audit']==result['routing_audit']
    root=ET.fromstring(data['image']['svg'])
    assert all(pin.get('fill')=='none' for pin in root.iter() if pin.get('data-pin'))


@pytest.mark.parametrize(('first','second','code'),[
    ('LCD1.SDA','LCD1.SCL','hardware_i2c'),
    ('BZ1.+','BZ1.-','module_ground_supply'),
    ('BZ1.S','S1.S','analog_only'),
    ('S1.S','LCD1.GND','sensor_output_rail'),
])
def test_changed_connections_are_rechecked(first,second,code):
    d=draft_local('Arduino Nano, KS0061, KS0048 on A7 and KS0349 active buzzer on D7')
    for net in d.nets:
        net.pins=[{first:second,second:first}.get(p,p) for p in net.pins]
    response=client.post('/v2/validate',json=d.model_dump())
    assert code in {e['code'] for e in response.json()['errors']}


def test_interleaved_gpio_rows_remain_on_the_requested_headers():
    prompt = 'Classic Nano powered by USB, HC-SR04 TRIG D12 ECHO D3, button on D5, KS0349 active buzzer on D8'
    r = client.post('/v2/draft',json={'prompt':prompt}).json()
    assert not r['routing_audit']['undotted_crossings']
    assert r['routing_audit']['label_only_nets']==['5V','GND']
    rows = [row['terminals'] for row in r['connection_table']]
    assert ['U1 D12 (header 15)','S1 TRIG (position 2)'] in rows
    assert ['U1 D3 (header 6)','S1 ECHO (position 3)'] in rows
    assert ['U1 D8 (header 11)','BZ1 S'] in rows

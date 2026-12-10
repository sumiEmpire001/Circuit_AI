from pathlib import Path
from xml.etree import ElementTree as ET

from fastapi.testclient import TestClient

from app.main import app

PROMPT = (Path(__file__).with_name('fixtures')/'nano_water_alarm.txt').read_text()
EXPECTED_NETS = {
    '5V': {'U1.5V','S1.+','LCD1.VCC','BZ1.VCC'},
    'GND': {'U1.GND','S1.-','LCD1.GND','D1.K','D2.K','BZ1.GND'},
    'WATER_ANALOG': {'U1.A0','S1.S'},
    'SDA': {'U1.A4','LCD1.SDA'},
    'SCL': {'U1.A5','LCD1.SCL'},
    'RED_DRIVE': {'U1.D6','R1.1'},
    'RED_ANODE': {'R1.2','D1.A'},
    'GREEN_DRIVE': {'U1.D7','R2.1'},
    'GREEN_ANODE': {'R2.2','D2.A'},
    'BUZZER_SIG': {'U1.D8','BZ1.SIG'},
}


def test_user_nano_water_alarm_prompt_through_studio_draft():
    result = TestClient(app).post('/v2/draft',json={'parser':'auto','prompt':PROMPT})
    assert result.status_code==200,result.text
    body = result.json()
    assert {c['ref']:c['part'] for c in body['design']['components']} == {
        'U1':'arduino_nano_classic','S1':'water_level_analog','LCD1':'lcd1602_i2c_5v',
        'BZ1':'active_buzzer_5v','D1':'led','D2':'led','R1':'resistor','R2':'resistor',
    }
    assert {c['ref']:c['value'] for c in body['design']['components'] if c['ref'] in ('D1','D2','R1','R2')} == {
        'D1':'Red','D2':'Green','R1':'220 ohm','R2':'220 ohm',
    }
    assert {n['name']:set(n['pins']) for n in body['design']['nets']}==EXPECTED_NETS
    assert not body['validation']['errors']
    for text in ('Rain is falling','Sun is out'):
        assert any(text in note for note in body['design']['notes'])
    audit = body['routing_audit']
    assert audit['passed'] and not audit['conflicts'] and audit['undotted_crossings']==0
    assert set(audit['continuous_nets'])==EXPECTED_NETS.keys()-{'5V','GND'}
    assert set(audit['label_only_nets'])=={'5V','GND'}
    nodes = list(ET.fromstring(body['image']['svg']).iter())
    endpoint_labels = {n.get('data-pin-number'):n.text for n in nodes if n.get('data-pin-number')}
    assert set.union(*EXPECTED_NETS.values()) <= endpoint_labels.keys()
    for rail in ('5V','GND'):
        assert sum(n.get('data-label-net')==rail for n in nodes)==len(EXPECTED_NETS[rail])


def test_nano_alarm_uses_the_stated_pin_and_flags_conflicting_pins():
    client = TestClient(app)
    valid = client.post('/v2/draft',json={'prompt':PROMPT.replace('SIG to Nano D8','SIG to Nano D9')})
    assert valid.status_code==200,valid.text
    nets = {n['name']:set(n['pins']) for n in valid.json()['design']['nets']}
    assert nets['BUZZER_SIG']=={'U1.D9','BZ1.SIG'}
    invalid = client.post('/v2/draft',json={'prompt':PROMPT.replace('SIG to Nano D8','SIG to Nano D7')})
    assert invalid.status_code==422
    assert 'separate Nano pins' in invalid.json()['detail']

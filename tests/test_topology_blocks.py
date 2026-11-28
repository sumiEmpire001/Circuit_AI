import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.topology_blocks import classify_block

SENSOR = 'Assemble an LM35DT TO-220 as a single-supply analog temperature sensor. Supply it from 7 V and expose the analog output and return to a two pin connector.'
REGULATOR = 'Design a 2.5 V LM1117DT-2.5/NOPB LDO regulator from a 6 V DC supply. Fit a 22 uF tantalum capacitor on both the input and output, returned to common ground. Bring out the regulated output and ground on a two pin header.'


@pytest.mark.parametrize('prompt,intent,part,values,expected', [
    (SENSOR,'temperature_sensor','lm35dt',{'V1':'7 V'},
     {'VCC':{'V1.+','U1.1'},'VOUT':{'U1.3','J1.1'},'RETURN':{'V1.-','U1.2','J1.2'}}),
    (REGULATOR,'fixed_ldo','lm1117dt_25',{'V1':'6 V','C1':'22 uF','C2':'22 uF'},
     {'VIN':{'V1.+','U1.3','C1.+'},'VOUT':{'U1.2','C2.+','J1.1'},
      'RETURN':{'V1.-','U1.1','C1.-','C2.-','J1.2'}}),
])
def test_unseen_phrasings_and_hardware_options(prompt,intent,part,values,expected):
    assert classify_block(prompt)==intent
    result=TestClient(app).post('/v2/draft',json={'prompt':prompt})
    assert result.status_code==200,result.text[:400]
    data=result.json()
    assert not data['validation']['errors']
    assert {net['name']:set(net['pins']) for net in data['design']['nets']}==expected
    by_ref={c['ref']:c for c in data['design']['components']}
    assert by_ref['U1']['part']==part
    assert {ref:by_ref[ref]['value'] for ref in values}==values


@pytest.mark.parametrize('prompt', [
    SENSOR.replace('7 V','3 V'),SENSOR.replace('TO-220','TO-92'),
    SENSOR + ' Connect an LED to the output.',
    REGULATOR.replace('22 uF','1 uF'),REGULATOR.replace('2.5 V','3.3 V',1),
    REGULATOR.replace('6 V DC','3 V DC'),
])
def test_blocks_fail_closed_on_extra_or_conflicting_constraints(prompt):
    assert TestClient(app).post('/v2/draft',json={'prompt':prompt}).status_code==422

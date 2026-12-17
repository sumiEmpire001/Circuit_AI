import json
from pathlib import Path

import pytest

from app.circuitlm import draft_local
from app.sensor_intent import classify

CASES = json.loads((Path(__file__).parents[1]/'training/benchmarks/conversation8.json').read_bytes())['cases']


@pytest.mark.parametrize('case',CASES,ids=lambda c:c['id'])
def test_conversation_graph(case):
    design = draft_local(case['prompt'])
    assert {c.ref:[c.part,c.value or ''] for c in design.components} == case['components']
    assert sorted(sorted(n.pins) for n in design.nets) == sorted(sorted(g) for g in case['nets'].values())


@pytest.mark.parametrize('goal', [
    'show me how warm it gets', 'how bright is my room', 'how far away is it',
    'please do not measure noise', 'monitor humidity', 'track the temperature at 240 volts',
    'tell me how hot and loud it gets', 'check the room', 'please check how things are',
    'monitor sound without the lcd', 'check water level on d7', 'turn on a heater when cold',
])
def test_reject_unmet_or_unknown_requests(goal):
    with pytest.raises(ValueError):
        draft_local(goal+' using a classic Nano, KS0349 analog sound, KS0349 active buzzer, button, KS0349 analog rotation.')


def test_no_inventory_override():
    assert classify('what is this') is None
    for detail in ('LM35DZ on A0, KS0048 on A0','LM35DZ and an unknown motor','LM35DZ on A7'):
        with pytest.raises(ValueError):
            draft_local('Can you check how cold it is using Arduino Uno R3, KS0061, button, '+detail)

from pathlib import Path
import json
import pytest

from app.circuitlm import draft_local
from app.design import check_design
from app.project_briefs import model,recognize
from app.route_repair import render_repaired
from training.projects.train import examples
from training.projects.evaluate import cases, evaluate, topics


@pytest.mark.parametrize('case',cases,ids=lambda c:c['id'])
def test_firmware_design(case):
    design=draft_local(case['prompt'])
    assert {c.ref:[c.part,c.value] for c in design.components}==case['components']
    if case['id'].endswith('_five'):
        assert len(design.components)==len({c.part for c in design.components})==5
    assert sorted(sorted(n.pins) for n in design.nets)==sorted(sorted(g) for g in case['nets'].values())
    checks=check_design(design)
    assert not checks['errors']
    audit=render_repaired(design,checks)[-1]
    assert audit['passed'] and not audit['undotted_crossings']
    assert set(audit['continuous_nets'])=={n.name for n in design.nets if not n.label_only}


def test_pinned_profiles_and_prompts():
    refs=json.loads((Path(__file__).parents[1]/'training/projects/sources.json').read_text())
    assert set(refs)==set(topics)==set(model()['profiles'])
    for name,profile in model()['profiles'].items():
        assert all(profile[b]==refs[name][b] for b in ('uno','esp'))
    assert set(evaluate().values())=={'exact'}
    prompts=list(examples())
    assert len(set(p for p,k in prompts))==len(prompts)==3072
    assert not set(p for p,k in prompts).intersection(c['prompt'] for c in cases)
    assert all(recognize(p.lower())==key for p,key in prompts)


@pytest.mark.parametrize('prompt',[
    'Draw the greenhouse controller', 'Energy Pulse Monitor on Uno R3 with mains',
    'Workshop Air Watch with a real gas sensor on ESP32',
    'Irrigation scheduler with pump on ESP32', 'Coldchain Recorder on Arduino Mega',
    'SensorFleet on ESP32 with 5V on GPIO34', 'greenhouse controller on ESP32 S3',
    'Greenhouse controller for Arduino Uno R3 with a relay and fan',
    'sensorfleet and accessible doorbell on ESP32', 'water level watch on ESP32 with direct echo',
    'Irrigation scheduler for Arduino Uno R3 with tank switch on D8',
    'SensorFleet on Arduino Uno R3 with 10k pot on A3',
    'Energy pulse monitor on Uno R3 with a 220 ohm resistor',
    'Accessible doorbell on ESP32 with speaker', 'Sensorfleet on Arduino Uno R3 and ESP32',
])
def test_conflicting_requests(prompt):
    with pytest.raises(ValueError):
        draft_local(prompt)


@pytest.mark.parametrize('prompt,expected',[
    ('Water Level Watch on ESP32 with echo on GPIO26','ECHO_PIN to GPIO27'),
    ('Greenhouse controller on Uno R3 with pump LED on D8','PUMP_LED to D9'),
    ('SensorFleet on Arduino Uno R3 with pot on A4','SENSOR_POT to A0'),
    ('Accessible doorbell on Uno with button on D3','BUTTON_PIN to D2'),
    ('Irrigation scheduler on ESP32 with tank switch on GPIO27','TANK_SWITCH to GPIO4'),
])
def test_identify_conflict(prompt,expected):
    with pytest.raises(ValueError,match=expected):
        draft_local(prompt)

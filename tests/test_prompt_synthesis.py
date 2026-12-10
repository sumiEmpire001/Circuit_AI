from pathlib import Path
import json
import pytest

from app.circuitlm import draft_local
from app.design import check_design
from app.route_guard import audit_routes

FIXTURE = Path(__file__).resolve().parents[1] / 'training/prompt_scale/holdout.json'


@pytest.mark.parametrize('case',json.loads(FIXTURE.read_text())['cases'],ids=lambda case:case['id'])
def test_new_inventory_and_prose_recover_the_expected_graph(case):
    design = draft_local(case['prompt'])
    assert {c.ref:[c.part,c.value] for c in design.components} == case['components']
    assert {n.name:set(n.pins) for n in design.nets} == {k:set(v) for k,v in case['nets'].items()}
    assert not check_design(design)['errors']


def test_unqualified_inventory_needs_the_function():
    with pytest.raises(ValueError,match='what it should do'):
        draft_local('8 V DC source, two-pin connector, three-pin connector, 2.2 kohm resistor, 47 nF capacitor')


def test_conflicting_instructions_do_not_use_a_template():
    with pytest.raises(ValueError,match='clearer wiring'):
        draft_local('RC low pass filter and high pass filter using 8 V DC source, two-pin connector, '
                    'three-pin connector, 2.2 kohm resistor, 47 nF capacitor')


def test_mains_installation_prompt_requires_application_details():
    with pytest.raises(ValueError,match='jurisdiction'):
        draft_local('Wire my house wiring with a consumer unit, breakers, sockets, a fan and lights.')


def test_route_guard_rejects_contact_with_an_open_terminal():
    svg = '''<svg><path data-route-net="VCC" d="M 10 10 H 50"/>
        <circle data-pin="R1.1" data-net="VCC" cx="10" cy="10"/>
        <circle data-pin="J1.1" data-net="VCC" cx="50" cy="10"/>
        <path data-open-pin="U1.4" data-x="30" data-y="10" d="M 27 7 l 6 6"/></svg>'''
    audit = audit_routes(svg)
    assert not audit['passed']
    assert audit['conflicts'] == [{'nets':['VCC'],'reason':'route touches a foreign terminal','pin':'U1.4'}]


def test_six_component_button_keeps_the_requested_supply_bypass():
    design = draft_local(
        'Goal: Arduino Uno D2 active-low button and a supply bypass capacitor\n'
        'Parts: 5 V DC source, Arduino Uno R3, 12 kohm resistor, pushbutton, '
        'two-pin connector, 120 nF capacitor'
    )
    assert len(design.components)==6
    assert {n.name:set(n.pins) for n in design.nets} == {
        'SUPPLY':{'V1.+','U1.5V','R1.1','C1.1'},
        'BUTTON':{'U1.D2','R1.2','SW1.1','J1.1'},
        'RETURN':{'V1.-','U1.GND','J1.2','SW1.2','C1.2'},
    }


def test_inventory_error_identifies_the_unrecognized_entry():
    with pytest.raises(ValueError,match='Unrecognized component “unmarked sensor board”') as error:
        draft_local('Parts: 5 V DC source, unmarked sensor board, capacitor 100 nF, 10k resistor, two-pin connector')
    assert 'for Part' not in str(error.value)


def test_inventory_asks_for_the_board_variant():
    with pytest.raises(ValueError,match='“ESP32”.*exact board name'):
        draft_local('Parts: ESP32, 5 V DC source, 10k resistor, 100 nF capacitor, two-pin connector')


def test_common_parts_and_value_order_reach_the_normal_generator():
    draft = draft_local(
        'Goal: Arduino Uno active low D2 button and a supply bypass capacitor\n'
        'Parts: DC power supply 5 volts, Arduino Uno, resistor 12k, momentary pushbutton, '
        'two-pin connector, capacitor 120 nF'
    )
    assert {part.part:part.value for part in draft.components} == {
        'dc_source':'5 V','arduino_uno':'','resistor':'12 kohm',
        'pushbutton':'','connector2':'','capacitor':'120 nF',
    }
    assert {'U1.D2','R1.2','SW1.1','J1.1'} == set(next(net.pins for net in draft.nets if net.name=='BUTTON'))

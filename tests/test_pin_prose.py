import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
PROMPT = """Title: Adjustable divider with RC output.
Use a 5 V DC source named V1, a 22 kΩ resistor named R2, and a 3.3 kΩ resistor named R3.
Use a 22 nF capacitor named C4 and a connector named J2.
Connect V1 positive to R2 pin 1 on net SUPPLY.
Connect R2.2, R3.1, C4.1, and J2.1 on net OUTPUT.
Connect V1 negative, R3 pin 2, C4 pin 2, and J2 pin 2 on net RETURN."""


def submit(prompt):
    return client.post('/v2/draft',json={'parser':'local','prompt':prompt})


def test_unfamiliar_pin_prose_preserves_values_nets_and_polarity():
    response = submit(PROMPT)
    assert response.status_code==200, response.text
    result = response.json()
    assert {c['ref']:c['value'] for c in result['design']['components']} == {
        'V1':'5 V', 'R2':'22 kohm', 'R3':'3.3 kohm', 'C4':'22 nF', 'J2':'',
    }
    assert {n['name']:set(n['pins']) for n in result['design']['nets']} == {
        'SUPPLY': {'V1.+','R2.1'},
        'OUTPUT': {'R2.2','R3.1','C4.1','J2.1'},
        'RETURN': {'V1.-','R3.2','C4.2','J2.2'},
    }
    assert not result['validation']['errors']


@pytest.mark.parametrize('change',[
    lambda p:p+' Make the output exactly 3.3 V.',
    lambda p:p+' Connect R2.2 to J2.2 on net SHORT.',
    lambda p:p.replace('J2 pin 2','J2 pin 7'),
    lambda p:p.replace('22 nF','22 kg'),
    lambda p:p.replace('22 nF','22 MF'),
    lambda p:p.replace('22 kΩ resistor named R2','22 kΩ resistor named r3'),
])
def test_unrecognized_conflicting_and_incorrect_constraints_are_rejected(change):
    assert submit(change(PROMPT)).status_code==422


def test_timer_draft_and_verified_supply_range():
    result = submit('Make an NE555P astable timer.').json()
    design=result['design']
    assert len(design['nets'])==6
    assert result['routing_audit']['continuous_nets']==sorted(n['name'] for n in design['nets'])
    assert not result['validation']['errors']
    next(c for c in design['components'] if c['ref']=='V1')['value']='3.3 V'
    assert any(e['code']=='voltage_mismatch' for e in client.post('/v2/validate',json=design).json()['errors'])


def test_reference_first_declarations_and_unnamed_connections():
    prompt = """V1 is a 5 V DC source. R1 is a 330 ohm resistor. D1 is a red LED.
    Join V1 positive and R1.1. Connect R1.2 to D1.A on net N1.
    Join D1.K to V1 negative."""
    response=submit(prompt)
    assert response.status_code==200,response.text
    assert {n['name']:set(n['pins']) for n in response.json()['design']['nets']}=={
        'N2':{'V1.+','R1.1'},'N1':{'R1.2','D1.A'},'N3':{'D1.K','V1.-'},
    }


def test_unnamed_join_extends_named_net_without_inventing_a_second_node():
    prompt=PROMPT.replace('R2.2, R3.1, C4.1, and J2.1 on net OUTPUT',
                          'R2.2 and R3.1 on net OUTPUT. Join R3.1, C4.1 and J2.1')
    result=submit(prompt)
    assert result.status_code==200,result.text
    assert next(n['pins'] for n in result.json()['design']['nets'] if n['name']=='OUTPUT')==[
        'R2.2','R3.1','C4.1','J2.1'
    ]


def test_unnamed_join_cannot_short_two_named_nets_silently():
    result=submit(PROMPT+' Join R2.2 and R3.2.')
    assert result.status_code==422
    assert 'OUTPUT, RETURN' in result.json()['detail']


@pytest.mark.parametrize('current,status', [('100 mA',200),('.25 A',200),('0 A',422),('100 mV',422)])
def test_fuse_declaration_uses_positive_current_units(current,status):
    response=submit(
        f'Use a 5 V DC source named V1, a {current} fuse named F1 and a 470 ohm resistor named R1. '
        'Connect V1 positive to F1.1. Connect F1.2 to R1.1. Connect R1.2 to V1 negative.'
    )
    assert response.status_code==status
    if status==200:
        fuse=next(c for c in response.json()['design']['components'] if c['ref']=='F1')
        assert fuse['value']==(f'0{current}' if current.startswith('.') else current)


def test_terminal_annotations_must_agree_with_physical_number():
    prompt = (
        'Use a 5 V DC source named V1, an NE555P named U1 and a three pin header named J1. '
        'Wire V1 positive to U1 pin 8 (VCC). Tie V1 negative and U1 pin 1 (GND). '
        'Join U1 OUT and J1 terminal 2.'
    )
    response = submit(prompt)
    assert response.status_code == 200, response.text
    assert {frozenset(net['pins']) for net in response.json()['design']['nets']} == {
        frozenset(('V1.+', 'U1.8')), frozenset(('V1.-', 'U1.1')), frozenset(('U1.3', 'J1.2')),
    }
    rejected = submit(prompt.replace('pin 8 (VCC)', 'pin 7 (VCC)'))
    assert rejected.status_code == 422
    assert 'does not match physical terminal U1.7' in rejected.json()['detail']


def test_esp32_board_labels_resolve_without_choosing_an_ambiguous_ground():
    prompt = (
        'Use an esp32_devkitc_v4 named U1 and a two-pin header named J1. '
        'Tie U1 GPIO22 to J1.1. Tie U1 pin J3.7 (GND) to J1.2.'
    )
    response = submit(prompt)
    assert response.status_code == 200, response.text
    assert {frozenset(net['pins']) for net in response.json()['design']['nets']} == {
        frozenset(('U1.J3_3', 'J1.1')), frozenset(('U1.J3_7', 'J1.2')),
    }
    rejected = submit(prompt.replace('pin J3.7 (GND)', 'GND'))
    assert rejected.status_code == 422
    assert 'Ambiguous pin label U1.GND' in rejected.json()['detail']


def test_net_first_forms_and_explicit_open_output_preserve_pin_assignments():
    response = submit(
        'U1 is an SN74HC86N. J1 is a 2-pin header. '
        'Net INPUT joins J1.1 and U1 pin 1 (1A). On net RETURN, tie J1.2 and U1.7. '
        'Leave U1 pin 3 (1Y) open.'
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert {n['name']: set(n['pins']) for n in data['design']['nets']} == {
        'INPUT': {'J1.1', 'U1.1'}, 'RETURN': {'J1.2', 'U1.7'},
    }
    assert 'data-open-pin="U1.3"' in data['image']['svg']


@pytest.mark.parametrize('directive,detail', [
    ('Leave D1 cathode open.', 'D1.K is both wired and declared open.'),
    ('Leave V1 negative unconnected.', 'V1.- is required for the selected part.'),
    ('Leave D1.X open.', 'Unknown pin D1.X.'),
])
def test_open_directives_cannot_conflict_or_remove_required_pins(directive, detail):
    result = submit('Use a 5 V DC source named V1 and a red LED named D1. '
                    'Connect V1 positive to D1 cathode. '+directive)
    assert result.status_code == 422
    assert detail in result.json()['detail']


def test_datasheet_pin_spelling_retains_active_low_semantics():
    prompt = (
        'Use an SN74HC165N named U1 and a four-pin header named J1. '
        'Wire U1 SH/LD to J1.1. Wire U1 pin 15 (CLK INH) to J1.2. '
        'Wire U1 QH to J1.3. Wire U1 GND to J1.4.'
    )
    response = submit(prompt)
    assert response.status_code == 200, response.text
    assert {tuple(n['pins']) for n in response.json()['design']['nets']} == {
        ('U1.1','J1.1'), ('U1.15','J1.2'), ('U1.9','J1.3'), ('U1.8','J1.4'),
    }
    for unsafe in (prompt.replace('U1 QH','U1 /QH'),
                   prompt.replace('pin 15 (CLK INH)','pin 2 (CLK INH)')):
        assert submit(unsafe).status_code == 422


def test_package_qualifier_and_overbar_resolve_the_inverted_physical_pin():
    prompt = (
        'Use an SN74HC74N (PDIP-14) named U1 and a two-pin header named J1. '
        'Connect U1 1Q̅ to J1.1. Connect U1 GND to J1.2. Leave U1 1Q open.'
    )
    response = submit(prompt)
    assert response.status_code == 200, response.text
    assert response.json()['design']['nets'][0]['pins'] == ['U1.6','J1.1']
    mismatch = submit(prompt.replace('PDIP-14', 'SOIC-14'))
    assert mismatch.status_code == 422
    assert 'does not match the catalog entry' in mismatch.json()['detail']
    wrong_pin = submit(prompt.replace('U1 1Q̅', 'U1 pin 5 (1Q̅)'))
    assert wrong_pin.status_code == 422
    assert 'does not match physical terminal U1.5' in wrong_pin.json()['detail']


def test_written_unit_names_preserve_scale_and_polarity():
    response = submit(
        'V1 is a 12 volts DC source. F1 is a 450 milliamps fuse. '
        'C1 is a 12 microfarads polarized capacitor. Wire V1 positive to F1.1. '
        'Wire F1.2 to C1 positive. Wire C1 negative to V1 negative.'
    )
    assert response.status_code == 200, response.text
    assert {component['ref']:component['value'] for component in response.json()['design']['components']} == {
        'V1':'12 V','F1':'450 mA','C1':'12 uF',
    }


def test_install_and_mount_declarations_share_the_qualified_pin_parser():
    result = submit(
        'Mount an SN74HC151N as U1. Install a three-pin header as J1. '
        'For net SELECT, wire U1 A to J1.1. For net RESULT, wire U1 W to J1.2. '
        'For net RETURN, join U1 /G, U1 GND and J1.3. Leave U1 Y open.'
    )
    assert result.status_code == 200, result.text
    groups = {net['name']:set(net['pins']) for net in result.json()['design']['nets']}
    assert groups == {'SELECT':{'U1.11','J1.1'}, 'RESULT':{'U1.6','J1.2'},
                      'RETURN':{'U1.7','U1.8','J1.3'}}


def test_fit_declaration_and_together_preserve_units_and_named_terminals():
    response = submit(
        'Fit a 5 V DC source as V1 and a 10 millihenries inductor as L1. '
        'Join V1 positive and L1.1 together on net POS. Tie V1 negative to L1.2 together on net RETURN.'
    )
    assert response.status_code == 200,response.text
    design = response.json()['design']
    assert design['components'][1]['value'] == '10 mH'
    assert {n['name']:set(n['pins']) for n in design['nets']} == {
        'POS':{'V1.+','L1.1'}, 'RETURN':{'V1.-','L1.2'},
    }


def test_typographic_part_name_resolves_to_the_existing_catalog_entry():
    from app.constraint_parser import parse_component
    part = parse_component('HC‑SR04 ultrasonic sensor named U2')
    assert part == {'ref':'U2','part':'hc_sr04','value':''}

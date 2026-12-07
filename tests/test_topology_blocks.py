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

def test_nand_latch_binds_catalog_pins_and_rejects_missing_unused_gate_handling():
    prompt = ("Build an active low set-reset latch using two NAND gates from an SN74HC00N and a 3.3 V DC supply. "
              "Add a 47 kohm pull-up on reset, expose set and reset on a header and take Q out on a separate connector. "
              "Tie to ground the unused gates' inputs.")
    client=TestClient(app)
    result=client.post('/v2/draft',json={'prompt':prompt})
    assert result.status_code==200,result.text[:300]
    data=result.json()
    assert not data['validation']['errors']
    assert {n['name']:set(n['pins']) for n in data['design']['nets']}=={
        'VCC':{'V1.+','R1.1','U1.14'},
        'RETURN':{'V1.-','U1.7','J1.3','J2.2','U1.9','U1.10','U1.12','U1.13'},
        'RESET_N':{'J1.1','R1.2','U1.1'},'SET_N':{'J1.2','U1.5'},
        'Q':{'U1.6','U1.2','J2.1'},'Q_N':{'U1.3','U1.4'},
    }
    assert next(c for c in data['design']['components'] if c['ref']=='R1')['value']=='47 kohm'
    assert client.post('/v2/draft',json={'prompt':prompt.split('. Tie')[0]}).status_code==422


CLOCK = (
    'Create a Schmitt trigger RC clock using one gate from an SN74HC14N powered from a 3.3 V supply. '
    'Fit a 47 kΩ feedback resistor and a 10 nF timing capacitor to ground. '
    'Take the clock output and ground to a two pin connector and ground the unused inverter inputs.'
)
FILTERED_SENSOR = (
    'Assemble a filtered temperature sensor with an LM35DT TO-220 powered by a 7 V DC source. '
    'Add a 3.3 kΩ series resistor on the sensor output and a 68 nF shunt capacitor to ground after it. '
    'Bring out the filtered output and return on a two pin header.'
)
BUTTON = (
    'Make a 4.5 V button inverter using one gate from an SN74HC14N. '
    'Fit a momentary pushbutton to ground and a 27 kΩ pull up on the gate input so the output goes high when pressed. '
    'Take the output and ground out on a two pin connector. Ground the unused inverter inputs.'
)


@pytest.mark.parametrize('prompt,part,expected', [
    (CLOCK, 'sn74hc14n', {'VCC':{'V1.+','U1.14'}, 'CLOCK':{'U1.2','R1.1','J1.1'},
     'RETURN':{'V1.-','U1.7','U1.3','U1.5','U1.9','U1.11','U1.13','C1.2','J1.2'},
     'TIMING':{'U1.1','R1.2','C1.1'}}),
    (FILTERED_SENSOR, 'lm35dt', {'VCC':{'V1.+','U1.1'}, 'SENSOR':{'U1.3','R1.1'},
     'RETURN':{'V1.-','U1.2','C1.2','J1.2'}, 'FILTERED_OUT':{'R1.2','C1.1','J1.1'}}),
    (BUTTON, 'sn74hc14n', {'VCC':{'V1.+','U1.14','R1.1'}, 'OUTPUT':{'U1.2','J1.1'},
     'RETURN':{'V1.-','U1.7','U1.3','U1.5','U1.9','U1.11','U1.13','S1.2','J1.2'},
     'BUTTON':{'U1.1','R1.2','S1.1'}}),
])
def test_new_blocks_generalize_values_and_keep_exact_catalog_pins(prompt, part, expected):
    result = TestClient(app).post('/v2/draft', json={'prompt':prompt})
    assert result.status_code == 200, result.text[:500]
    data = result.json()
    components = {c['ref']:c['part'] for c in data['design']['components']}
    assert components['U1'] == part
    assert len(set(components.values())) == 5
    assert {n['name']:set(n['pins']) for n in data['design']['nets']} == expected
    assert not data['validation']['errors']


@pytest.mark.parametrize('prompt', [
    CLOCK.replace('3.3 V', '9 V'),
    CLOCK.replace('47 kΩ', '0 kΩ'),
    CLOCK.replace(' and ground the unused inverter inputs', ''),
    FILTERED_SENSOR.replace('TO-220', 'TO-92'),
    FILTERED_SENSOR.replace('68 nF', '0 nF'),
    BUTTON.replace('Ground the unused inverter inputs.', 'Ground the unused inverter outputs.'),
    BUTTON + ' Add a debounce capacitor.',
])
def test_new_blocks_reject_unsafe_incomplete_or_extra_constraints(prompt):
    result = TestClient(app).post('/v2/draft', json={'prompt':prompt})
    assert result.status_code == 422, result.text[:500]


NOR_BREAKOUT = (
    'Create a NOR gate breakout with one gate from an SN74HC02N and a 4.5 V supply. '
    'Fit a 47 nF decoupling capacitor across the supply. '
    'Expose A, B and ground on a three pin input connector and Y and ground on a two pin output connector. '
    'Ground the other gate inputs.'
)
WINDOW_BREAKOUT = (
    'Make a window comparator breakout with both channels from an LM2903P and a 9 V DC source. '
    'Add a 10 kohm pull up resistor from the output to the supply. '
    'Expose the signal, lower reference, upper reference and ground on a four pin input connector '
    'and the output and ground on a two pin output connector. '
    'Join the open collector outputs so the output is high inside the window.'
)


@pytest.mark.parametrize('prompt,values,groups', [
    (NOR_BREAKOUT, {'C1':'47 nF','V1':'4.5 V'},
     {'A':{'J1.1','U1.2'},'B':{'J1.2','U1.3'},'Y':{'U1.1','J2.1'}}),
    (WINDOW_BREAKOUT, {'R1':'10 kohm','V1':'9 V'},
     {'SIGNAL':{'J1.1','U1.3','U1.6'},'LOWER':{'J1.2','U1.2'},'UPPER':{'J1.3','U1.5'},
      'OUTPUT':{'U1.1','U1.7','R1.2','J2.1'}}),
])
def test_breakouts_generalize_without_reusing_physical_pin_numbers(prompt, values, groups):
    response = TestClient(app).post('/v2/draft', json={'prompt':prompt})
    assert response.status_code == 200, response.text[:500]
    draft = response.json()
    assert not draft['validation']['errors']
    parts = {component['ref']:component['value'] for component in draft['design']['components']}
    nets = {net['name']:set(net['pins']) for net in draft['design']['nets']}
    assert len(parts) == 5
    assert {ref:parts[ref] for ref in values} == values
    assert {name:nets[name] for name in groups} == groups


@pytest.mark.parametrize('prompt,detail', [
    (NOR_BREAKOUT.replace('SN74HC02N','SN74HC86N'), 'matching logic package'),
    (WINDOW_BREAKOUT.replace('10 kohm','1 kohm'), 'less than 5 mA'),
    (WINDOW_BREAKOUT.replace('high inside the window','low inside the window'), 'needs clarification'),
])
def test_breakout_synthesis_checks_polarity_package_and_sink_current(prompt, detail):
    response = TestClient(app).post('/v2/draft', json={'prompt':prompt})
    assert response.status_code == 422
    assert detail in response.json()['detail']


SELECTOR = (
    'Create a two to one multiplexer using channel 1 from an SN74HC157N and a 4.5 V supply. '
    'Add a 47 nF supply decoupling capacitor across the supply. '
    'Expose A, B, select and ground on a four pin input connector and Y and ground on a two pin output connector. '
    'Select A when select is low and B when select is high. Hold the strobe enabled and ground unused data inputs.'
)
DECODER = (
    'Draft an active low address decoder using an SN74HC138N and a 3.3 V supply. '
    'Fit a 68 nF bypass capacitor across the supply. '
    'Route A, B, C and ground to a four pin input header and Y0, Y1 and ground to a three pin output header. '
    'Keep the decoder enabled and leave the other outputs unconnected.'
)


@pytest.mark.parametrize('prompt,groups', [
    (SELECTOR, {'A':{'J1.1','U1.2'}, 'B':{'J1.2','U1.3'}, 'SELECT':{'J1.3','U1.1'},
                'Y':{'J2.1','U1.4'}, 'VCC':{'V1.+','U1.16','C1.1'},
                'RETURN':{'V1.-','U1.8','C1.2','J1.4','J2.2','U1.15',
                          'U1.5','U1.6','U1.10','U1.11','U1.13','U1.14'}}),
    (DECODER, {'A':{'J1.1','U1.1'}, 'B':{'J1.2','U1.2'}, 'C':{'J1.3','U1.3'},
               'Y0':{'U1.15','J2.1'}, 'Y1':{'U1.14','J2.2'},
               'VCC':{'V1.+','U1.16','U1.6','C1.1'},
               'RETURN':{'V1.-','U1.8','U1.4','U1.5','C1.2','J1.4','J2.3'}}),
])
def test_selector_decoder_apply_verified_enable_truth_tables(prompt, groups):
    response = TestClient(app).post('/v2/draft', json={'prompt':prompt})
    assert response.status_code == 200, response.text[:500]
    draft = response.json()
    assert {n['name']:set(n['pins']) for n in draft['design']['nets']} == groups
    assert not draft['validation']['errors']


@pytest.mark.parametrize('prompt', [
    SELECTOR.replace('4.5 V','12 V'),
    SELECTOR.replace('low and B when select is high','high and B when select is low'),
    SELECTOR.replace('ground unused data inputs','leave unused data inputs floating'),
    DECODER.replace('active low','active high'),
    DECODER.replace('leave the other outputs unconnected','tie the other outputs to ground'),
])
def test_selector_decoder_refuse_extra_or_incompatible_constraints(prompt):
    response = TestClient(app).post('/v2/draft', json={'prompt':prompt})
    assert response.status_code == 422, response.text[:500]


CLOCK_DIVIDER = (
    'Create a divide by two clock breakout using the first flip flop from an SN74HC74N and a 4.5 V source. '
    'Fit a 47 nF bypass capacitor across the supply. '
    'Expose clock, active low clear and ground on a three pin input connector and Q and ground on a two pin output connector. '
    'Wire the inverted output back to D, hold both presets and the spare clear inactive and ground the spare clock and data inputs.'
)
COUNTER_BREAKOUT = (
    'Make a free running binary counter breakout with an SN74HC161N and a 3.3 V supply. '
    'Add a 150 nF decoupling capacitor across the supply. '
    'Bring clock, active-low clear and ground to a three pin input header and QA, QD, carry and ground to a four pin output header. '
    'Enable counting, keep parallel load inactive and ground all four parallel inputs.'
)


@pytest.mark.parametrize('prompt,required', [
    (CLOCK_DIVIDER, {'FEEDBACK':{'U1.6','U1.2'}, 'CLEAR_N':{'J1.2','U1.1'},
                     'VCC':{'V1.+','U1.14','U1.4','U1.10','U1.13','C1.1'}}),
    (COUNTER_BREAKOUT, {'CARRY':{'U1.15','J2.3'}, 'CLEAR_N':{'J1.2','U1.1'},
                        'VCC':{'V1.+','U1.16','U1.7','U1.9','U1.10','C1.1'}}),
])
def test_sequential_blocks_use_physical_feedback_and_enable_pins(prompt, required):
    result = TestClient(app).post('/v2/draft', json={'prompt':prompt})
    assert result.status_code == 200, result.text[:500]
    payload = result.json()
    nets = {n['name']:set(n['pins']) for n in payload['design']['nets']}
    assert {name:nets[name] for name in required} == required
    assert not payload['validation']['errors']


@pytest.mark.parametrize('prompt', [
    CLOCK_DIVIDER.replace('inverted output','noninverted output'),
    CLOCK_DIVIDER.replace('presets and the spare clear inactive','presets and the spare clear active'),
    COUNTER_BREAKOUT.replace('load inactive','load active'),
    COUNTER_BREAKOUT.replace('3.3 V','9 V'),
])
def test_sequential_blocks_reject_conflicting_polarity_and_supply(prompt):
    result = TestClient(app).post('/v2/draft', json={'prompt':prompt})
    assert result.status_code == 422, result.text[:500]


TRIMMED_DIVIDER = (
    'Draw a filtered adjustable divider with a 12 V DC source. '
    'Fit a 25 kohm potentiometer as the upper rheostat with its wiper tied to the tap end and a 12 kohm lower resistor. '
    'Place a 220 nF capacitor across the lower resistor and bring out tap and ground on a two pin header.'
)
CAPTURE = (
    'Create a two bit parallel capture breakout using an SN74HC165N and a 3.3 V source. '
    'Fit a 68 nF decoupling capacitor across the supply. '
    'Expose H, G, clock and active low load on a four pin input connector and QH and ground on a two pin output connector. '
    'Ground clock inhibit, serial input and all unused parallel inputs. Leave the complementary output unconnected.'
)


@pytest.mark.parametrize('prompt,critical', [
    (TRIMMED_DIVIDER, {'SUPPLY':{'V1.+','RV1.1'}, 'TAP':{'RV1.2','RV1.W','R1.1','C1.1','J1.1'},
                       'RETURN':{'V1.-','R1.2','C1.2','J1.2'}}),
    (CAPTURE, {'H':{'J1.1','U1.6'},'G':{'J1.2','U1.5'},'CLOCK':{'J1.3','U1.2'},
               'LOAD_N':{'J1.4','U1.1'},'QH':{'U1.9','J2.1'}}),
])
def test_divider_and_parallel_capture_bind_requested_roles(prompt, critical):
    response = TestClient(app).post('/v2/draft', json={'prompt':prompt})
    assert response.status_code == 200,response.text[:500]
    data = response.json()
    assert len({component['part'] for component in data['design']['components']}) == 5
    nets = {net['name']:set(net['pins']) for net in data['design']['nets']}
    assert {name:nets[name] for name in critical} == critical
    assert not data['validation']['errors']


@pytest.mark.parametrize('prompt', [
    TRIMMED_DIVIDER.replace('tap end','supply end'),
    TRIMMED_DIVIDER.replace('25 kohm','0 kohm'),
    CAPTURE.replace('active low load','active high load'),
    CAPTURE.replace('Ground clock inhibit','Leave clock inhibit floating'),
    CAPTURE.replace('complementary output unconnected','complementary output grounded'),
])
def test_divider_and_capture_request_missing_or_conflicting_constraints(prompt):
    response = TestClient(app).post('/v2/draft', json={'prompt':prompt})
    assert response.status_code == 422,response.text[:500]


TIMER = (
    'Create a monostable timer breakout using a TLC555CP and a 9 V supply. '
    'Fit a 47 kohm timing resistor and a 220 nF timing capacitor. '
    'Bring active low trigger, output and ground to a three pin connector. '
    'Keep reset inactive and leave the control pin unconnected.'
)
HISTORY = (
    'Draw a serial history breakout using an SN74HC164N and a 5 V DC source. '
    'Fit a 68 nF decoupling capacitor across the supply. '
    'Expose data, clock, active low clear and ground on a four pin input connector and QA, QH and ground on a three pin output connector. '
    'Wire data into A, hold B high and leave the other outputs unconnected.'
)


def test_monostable_estimate_depends_on_actual_topology():
    client = TestClient(app)
    response = client.post('/v2/draft', json={'prompt':TIMER})
    assert response.status_code == 200,response.text[:500]
    data = response.json()
    assert data['calculations'][0]['pulse_width_s'] == pytest.approx(0.011374)
    assert not data['validation']['errors']
    nets = {net['name']:net for net in data['design']['nets']}
    assert set(nets['TIMING']['pins']) == {'R1.2','C1.1','U1.6','U1.7'}
    nets['OUTPUT']['pins'] = ['U1.3','J1.1']
    nets['TRIGGER_N']['pins'] = ['J1.2','U1.2']
    assert client.post('/v2/render',json={'design':data['design']}).json()['calculations'] == []


def test_history_has_b_high_and_first_and_last_output_taps():
    response = TestClient(app).post('/v2/draft', json={'prompt':HISTORY})
    assert response.status_code == 200,response.text[:500]
    data = response.json()
    nets = {net['name']:set(net['pins']) for net in data['design']['nets']}
    assert nets['QA'] == {'U1.3','J2.1'} and nets['QH'] == {'U1.13','J2.2'}
    assert nets['VCC'] == {'U1.14','U1.2','V1.+','C1.1'}
    assert not data['validation']['errors']


@pytest.mark.parametrize('prompt', [
    TIMER.replace('9 V','3.3 V'),
    TIMER.replace('220 nF','0 nF'),
    TIMER.replace('active low trigger','active high trigger'),
    HISTORY.replace('hold B high','hold B low'),
])
def test_new_blocks_reject_unverified_supply_or_polarity(prompt):
    response = TestClient(app).post('/v2/draft', json={'prompt':prompt})
    assert response.status_code == 422,response.text[:500]

"""Independent pin reservations, part variants, and guard cases."""
from itertools import permutations

import pytest

from app.circuitlm import draft_local
from app.multi_api import result_for
from scripts.routing_stress import snapshot
from scripts.routing_measurement import measure


def graph(text):
    design = draft_local('Classic Arduino Nano, '+text)
    return {pin:set(n.pins) for n in design.nets for pin in n.pins}


def test_package_specific_connections_and_late_reservation():
    nets = graph('LM35DT, LM35DZ to A0 and KS0349 analog temperature on A7')
    assert nets['U1.A1']=={'U1.A1','S1.3'}
    assert nets['U1.A0']=={'U1.A0','S2.2'}
    assert nets['U1.A7']=={'U1.A7','S3.S'}
    assert nets['U1.GND']=={'U1.GND','S1.2','S2.3','S3.-'}
    assert nets['U1.5V']=={'U1.5V','S1.1','S2.1','S3.+'}


def test_reorder_and_explicit_assignment():
    for modules in permutations(['KS0349 analog sound','button on D2','HC-SR04','1602 I2C LCD']):
        nets = graph('; '.join(modules))
        assert next(p for p in nets['U1.D3'] if p!='U1.D3').endswith('.TRIG')
        assert next(p for p in nets['U1.D4'] if p!='U1.D4').endswith('.ECHO')
        assert 'LCD1.SDA' in nets['U1.A4']
        assert 'SW1.1' in nets['U1.D2']


@pytest.mark.parametrize('text',[
    'KS0048 on A4, 1602 I2C LCD', 'KS0048 to D4','HC-SR04 TRIG D8 ECHO D8',
    'HC-SR04 and switch to 12V','LM35DZ and unknown humidity probe',
    'LM35DZ and bare buzzer','KS0048 and green LED','KS0048 and red LED via 20 ohm resistor',
    'two I2C 16x2 LCDs','7 analog water sensors and I2C 16x2 LCD','six HC-SR04 sensors',
    'two LM35DZ to A0','HC-SR04 and DHT22','KS0349 rotation and DS18B20','3.3V analog water sensor',
    'LM35DZ, HC-SR04 TRIG D1 ECHO D5','KS0048 to A8','LM35DZ on A2 with Arduino Nano',
    'KS0048 and a 3V3 relay','KS0048. Show temperature','KS0048 and blue LED reversed',
])
def test_no_partial_or_unsupported_wiring(text):
    with pytest.raises(ValueError):
        graph(text)


@pytest.mark.parametrize('prompt',[
    'two Arduino Nano and analog water sensors',
    'Arduino Nano 33 BLE with LM35DZ','Arduino Nano Every and a button and HC-SR04',
])
def test_other_boards_are_not_classic(prompt):
    with pytest.raises(ValueError):
        draft_local(prompt)


def test_repeated_channels_at_supported_pin_capacity():
    design = draft_local('Arduino Nano with eight analog water sensors, five HC-SR04 sensors and a pushbutton')
    assert len(design.components)==15
    data = result_for(design)
    assert not data['validation']['errors']
    geometry = measure(snapshot(data['image']['svg']),{n.name:n.pins for n in design.nets})
    assert geometry['strict_passed']==19
    assert geometry['strict_failures']=={'GND':['label only'],'5V':['label only']}
    assert geometry['undotted_crossings']==0


def test_mixed_kit_and_explicit_late_bus():
    nets = graph('KS0349 soil moisture, KS0349 analog temperature, KS0349 analog rotation, '
                 'KS0349 photocell, KS0349 analog sound, KS0048, I2C 16x2 LCD')
    for i,pin in enumerate([0,1,2,3,6,7],1):
        assert f'S{i}.S' in nets[f'U1.A{pin}']


def test_custom_sensor_needs_explicit_interface_and_warning():
    design = draft_local('Classic Nano, custom 5V analog sensor Soil42 with VCC, GND and AO pins on A6')
    data = result_for(design)
    assert data['connection_table'][-1]['terminals']==['U1 A6 (header 25)','S1 AO']
    assert data['design']['components'][1]['value']=='SOIL42'
    assert any(w['code']=='custom_unverified' for w in data['validation']['warnings'])
    with pytest.raises(ValueError):
        graph('custom 5V analog sensor Soil42 on A6')


def test_pin_table_uses_package_numbers_and_polarity():
    for led in ('red LED, 330 ohm resistor','330 Ω resistor for a red LED','red LED via 330 ohm resistor'):
        data = result_for(draft_local('Arduino Nano, LM35DZ, 16x2 I2C LCD, '+led))
        rows = [entry['terminals'] for entry in data['connection_table']]
        assert ['U1 A0 (header 19)','S1 VOUT (2)'] in rows
        assert ['U1 A4 SDA (header 23)','LCD1 SDA'] in rows
        assert ['R1 2','D1 A (anode)'] in rows
        assert 'D1 K (cathode)' in rows[1]

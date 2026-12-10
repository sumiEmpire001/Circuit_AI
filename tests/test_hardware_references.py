from hashlib import sha256
from xml.etree import ElementTree as ET

from fastapi.testclient import TestClient

from app.catalog import CATALOG, HARDWARE_HEADERS
from app.constraint_parser import resolve_terminal
from app.main import app
from app.symbol_library import additions, drawing, registry
from test_nano_alarm import EXPECTED_NETS, PROMPT


def test_nano_alarm_art_changes_without_changing_the_ten_nets():
    result = TestClient(app).post('/v2/draft',json={'prompt':PROMPT})
    assert result.is_success,result.text
    draft = result.json()
    assert {net['name']:set(net['pins']) for net in draft['design']['nets']}==EXPECTED_NETS
    svg = ET.fromstring(draft['image']['svg'])
    assert {node.get('data-hardware-art') for node in svg.iter() if node.get('data-hardware-art')} == {
        'arduino_nano_classic','water_level_analog','lcd1602_i2c_5v','active_buzzer_5v',
    }
    pin_labels = {node.get('data-pin-number'):node.text for node in svg.iter()
                  if node.get('data-pin-number')}
    assert pin_labels['U1.D6']=='D6 / 9'
    assert pin_labels['U1.A4']=='A4 SDA / 23'
    assert len(draft['routing_audit']['continuous_nets'])==8
    assert draft['routing_audit']['undotted_crossings']==0


def test_nano_physical_header_numbers_resolve_without_losing_duplicate_ground_pins():
    nano = CATALOG['arduino_nano_classic']
    assert len(nano['header_numbers'])==30
    assert set(nano['header_numbers'])==set(nano['pins'])
    board = {'U1':{'part':'arduino_nano_classic'}}
    assert resolve_terminal('U1.9 (D6)',board)=='U1.D6'
    assert resolve_terminal('U1.4 (GND)',board)=='U1.GND'
    assert resolve_terminal('U1.29 (GND)',board)=='U1.GND2'


def test_sparkfun_reference_serves_the_original_and_uses_jp2_pin_numbers():
    response = TestClient(app).get('/v2/hardware-source/sparkfun_bme280_sen13676')
    assert response.is_success
    assert sha256(response.content).hexdigest()==HARDWARE_HEADERS['sparkfun_bme280']['sha256']
    raw = ET.fromstring(response.content)
    expected = {pin.get('pin'):net.get('name')
                for net in raw.findall('./drawing/schematic/sheets/sheet/nets/net')
                for pin in net.findall('.//pinref[@part="JP2"]')}
    assert expected==CATALOG['sparkfun_bme280_sen13676']['pin_labels']
    assert expected['5']=='3.3V' and expected['6']=='GND'


def test_additive_symbol_import_resolves_each_new_vector():
    names=additions()['entries']
    assert len(names)==372
    assert len(registry())==10522
    assert all(drawing(name)['terminals'] for name in names)

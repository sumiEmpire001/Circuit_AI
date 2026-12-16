"""Board and module interfaces for ESP32 wiring briefs."""
ESPRESSIF = 'https://docs.espressif.com/projects/esp-idf/en/v5.0/esp32/hw-reference/esp32/get-started-devkitc.html'
AOSONG = 'https://aosong.com/uploadfiles/2025/04/20250417105409216.pdf'
HCSR04 = 'https://cdn.sparkfun.com/datasheets/Sensors/Proximity/HCSR04.pdf'
HEADER_J2 = '3V3 EN VP VN IO34 IO35 IO32 IO33 IO25 IO26 IO27 IO14 IO12 GND IO13 D2 D3 CMD 5V'.split()
HEADER_J3 = 'GND IO23 IO22 TX RX IO21 GND IO19 IO18 IO5 IO17 IO16 IO4 IO0 IO2 IO15 D1 D0 CLK'.split()
PIN_NAMES = {'VP':'VP / GPIO36','VN':'VN / GPIO39','TX':'TX / GPIO1','RX':'RX / GPIO3',
             'D2':'D2 / GPIO9','D3':'D3 / GPIO10','CMD':'CMD / GPIO11','D1':'D1 / GPIO8',
             'D0':'D0 / GPIO7','CLK':'CLK / GPIO6'}


def board_pins():
    labels, roles, aliases = {}, {}, {}
    for header, names in [('J2',HEADER_J2),('J3',HEADER_J3)]:
        for index, name in enumerate(names,1):
            pin = f'{header}_{index}'
            labels[pin] = f'{header}.{index}  '+(PIN_NAMES.get(name) or name.replace('IO','GPIO',1))
            roles[pin] = ('power_out' if name=='3V3' else 'ground' if name=='GND' else
                          'power_in' if name=='5V' else 'input' if name in {'EN','VP','VN','IO34','IO35'}
                          else 'bidirectional')
            aliases.setdefault(name,pin)
            if name.startswith('IO'):
                aliases['GPIO'+name[2:]] = pin
    aliases.update(GPIO36=aliases['VP'],GPIO39=aliases['VN'])
    return roles, labels, aliases


BOARD_ROLES, BOARD_LABELS, BOARD_PIN = board_pins()


def module(name, symbol, pins, required=(), source=None, **extra):
    return dict(name=name,symbol=symbol,pins=pins,required=list(required),voltage=None,source=source,**extra)


def powered(name, signals, *, source=None, unused=(), pin_power='VCC', pin_ground='GND'):
    return module(name,'custom',{pin_power:'power_in',pin_ground:'ground',**signals},
                  (pin_power,pin_ground,*(pin for pin in signals if pin not in unused)),
                  source,no_connect=list(unused))


CONTROLLER_PARTS = {
    'esp32_devkitc_v4': module('ESP32 DevKitC V4','devkit',BOARD_ROLES,
        (BOARD_PIN['GND'],),ESPRESSIF,pin_labels=BOARD_LABELS,
        no_connect=[BOARD_PIN['5V']]),
    'water_level_analog': powered('Analog water level sensor',{'S':'output'},pin_power='+',pin_ground='-',
                                   source='https://docs.sunfounder.com/projects/vincent-kit/en/latest/components/component_water_module.html'),
    'hc_sr501': powered('HC-SR501 PIR',{'OUT':'output'}),
    'hc_sr04': powered('HC-SR04 ultrasonic',{'TRIG':'input','ECHO':'output'},source=HCSR04),
    'mq6_module': powered('MQ-6 LPG sensor module',{'AO':'output','DO':'output'},unused=('DO',)),
    'ir_flame_module': powered('Blue IR flame module',{'DO':'output','AO':'output'},unused=('AO',)),
    'hw484_optional': powered('HW-484 V0.2 · optional',{'D0':'output','A0':'output'},
                              pin_power='+',pin_ground='G',unused=('A0',)),
    'dht22_bare': module('DHT22 / AM2302 (bare SIP-4)','custom',
        {'1':'power_in','2':'bidirectional','3':'passive','4':'ground'}, ('1','2','4'), AOSONG,
        pin_labels={'1':'VCC','2':'DATA','3':'NC','4':'GND'},no_connect=['3']),
    'i2c_shifter_2ch': powered('Bidirectional I²C level shifter',
        {'HV':'power_in','LV1':'bidirectional','HV1':'bidirectional','LV2':'bidirectional','HV2':'bidirectional'},
        pin_power='LV'),
    'sg90_external': powered('SG90 servo',{'SIG':'input'}),
    'relay_5v_3v3_input': module('5 V relay module · 3.3 V input','custom',
        {'VCC':'power_in','GND':'ground','IN':'input','COM':'passive','NO':'passive','NC':'passive'},
        ('VCC','GND','IN')),
    'buzzer_bare': module('Bare two-pin buzzer','buzzer',{'+':'passive','-':'passive'},('+','-')),
    'rated_supply': module('External rated DC supply','source',{'+':'power_out','-':'ground'},('+','-')),
    'isolated_battery': module('Low-voltage battery','source',{'+':'passive','-':'passive'},('+','-')),
}

# Keyestudio KS0349 projects 19–22 and 24 use the marked S/+/- interface.
# Map by terminal marking, never infer header orientation from an illustration.
KIT_ANALOG = {
    'ks0349_temperature':'analog temperature',
    'ks0349_rotation':'analog rotation',
    'ks0349_photocell':'photocell',
    'ks0349_sound':'analog sound',
    'ks0349_soil':'soil moisture',
}
for part_id, description in KIT_ANALOG.items():
    CONTROLLER_PARTS[part_id] = powered(
        'KS0349 '+description, {'S':'output'}, pin_power='+', pin_ground='-',
        source='https://docs.keyestudio.com/projects/KS0349/en/latest/KS0349.html',
    )
    CONTROLLER_PARTS[part_id]['voltage'] = 5.0

# Header labels for the USB-powered Uno R3 board, distinct from the
# externally supplied logical Uno used in other topology templates.
CONTROLLER_PARTS['uno_r3_usb'] = module(
    'Arduino Uno R3 (USB)', 'controller',
    {'5V':'power_out','GND':'ground',**{f'D{i}':'bidirectional' for i in range(14)},
     **{f'A{i}':'bidirectional' for i in range(6)}},
    ('5V','GND'),'https://docs.arduino.cc/resources/pinouts/A000066-full-pinout.pdf',
    output_voltages={'5V':5.0},pin_labels={'A4':'SDA','A5':'SCL'},
    board_schematic='https://docs.arduino.cc/resources/schematics/A000066-schematics.pdf',
)
uno = CONTROLLER_PARTS['uno_r3_usb']
uno['pin_labels'] = {pin:uno['pin_labels'].get(pin,pin) for pin in uno['pins']}
CONTROLLER_PARTS['ks0061'] = powered(
    'KS0061 · I2C LCD1602',{'SDA':'bidirectional','SCL':'bidirectional'},
    source='https://docs.keyestudio.com/_/downloads/KS0061/en/latest/pdf/')
CONTROLLER_PARTS['ks0349_buzzer'] = powered(
    'KS0349 · active buzzer',{'S':'input'},pin_power='+',pin_ground='-',
    source='https://docs.keyestudio.com/projects/KS0349/en/latest/KS0349.html')
for part_id in ('ks0061','ks0349_buzzer','hc_sr04'):
    CONTROLLER_PARTS[part_id]['voltage'] = 5.0
CONTROLLER_PARTS['water_level_analog']['reference_5v']='https://docs.keyestudio.com/projects/KS0048/en/latest/docs/KS0048.html'
CONTROLLER_PARTS['hc_sr04']['connector_positions'] = {'VCC':1,'TRIG':2,'ECHO':3,'GND':4}

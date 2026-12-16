"""Compile scoped board wiring instructions into explicit terminal groups."""
from collections import defaultdict
import re

from app.controller_parts import BOARD_PIN
from app.design import Design
from app.module_heading import classify_heading

BOARD = re.compile(r'\besp32(?:[- ]wroom[- ]32(?:e)?)?\s+(?:devkitc?|development board)\b',re.I)
BLOCK = re.compile(r'^\s*(?:\d+[.)]\s+|[-*]\s+)?([^:\n]+):\s*',re.M)
GPIO = r'GPIO\s*(\d{1,2})(?:\s*\(\s*(?:VP|VN|SDA|SCL)\s*\))?'
RAILS = {'3v3':'P3V3','3.3 v':'P3V3','5 v':'EXT5V','+5v':'EXT5V','gnd':'GND','common gnd':'GND'}
LINK = re.compile(r'(?<![-\w])([A-Za-z0-9_+-]+)\s+(?:to|→)\s+('+GPIO+r'|common\s+GND|GND|3V3|3\.3\s*V|\+?5\s*V)(?!\w)',re.I)
DIVIDER = re.compile(r'route\s+(\w+)\s+through\s+(?:a\s+)?(?:separate\s+)?(\d+(?:\.\d+)?)\s*k\s*(?:Ω|ohm)s?\s+resistor\s+to\s+'+GPIO+r'\s*\.\s*(?:place|add)\s+(?:a\s+)?(?:separate\s+)?(\d+(?:\.\d+)?)\s*k\s*(?:Ω|ohm)s?\s+resistor\s+from\s+(?:the\s+)?GPIO\s*(\d+)\s+junction\s+to\s+GND',re.I)
PULLUP = re.compile(r'(?:add|use)\s+(?:a\s+)?(\d+(?:\.\d+)?)\s*k\s*(?:Ω|ohm)s?\s+pull[- ]up\s+from\s+(\w+)\s+to\s+3V3',re.I)

MODULES = (
    (r'water\s+level\s+sensor','water_level_analog','U','Sensors'),
    (r'hc[- ]sr501(?:\s+pir(?:\s+motion\s+sensor)?)?','hc_sr501','U','Sensors'),
    (r'(?:(?:upper|lower|front|rear|left|right)\s+)?hc[- ]sr04','hc_sr04','U','Sensors'),
    (r'mq[- ]?6(?:\s+lpg\s+gas\s+sensor\s+module)?','mq6_module','U','Sensors'),
    (r'(?:blue\s+)?ir\s+flame(?:\s+sensor)?\s+module','ir_flame_module','U','Sensors'),
    (r'(?:red\s+)?hw[- ]484(?:\s+v0\.2)?\s+module','hw484_optional','U','Optional sensor'),
    (r'(?:bare\s+four[- ]pin\s+)?dht22','dht22_bare','U','Sensors'),
    (r'sg90\s+servo','sg90_external','M','Outputs'),
    (r'(?:single[- ]channel\s+)?5\s*v\s+relay\s+module','relay_5v_3v3_input','K','Relay'),
    (r'(?:bare\s+two[- ]pin\s+)?buzzer','buzzer_bare','BZ','Buzzer'),
)
PORTS = {'dht22_bare':{'VCC':'1','DATA':'2','GND':'4'},'sg90_external':{'SIGNAL':'SIG'}}
EXPECTED_POWER = {
    'water_level_analog':{'+':'P3V3','-':'GND'},'hc_sr501':{'VCC':'EXT5V','GND':'GND'},
    'hc_sr04':{'VCC':'EXT5V','GND':'GND'},'mq6_module':{'VCC':'EXT5V','GND':'GND'},
    'ir_flame_module':{'VCC':'P3V3','GND':'GND'},'hw484_optional':{'+':'P3V3','G':'GND'},
    'dht22_bare':{'1':'P3V3','4':'GND'},'relay_5v_3v3_input':{'VCC':'EXT5V','GND':'GND'},
}
SIGNALS = {
    'water_level_analog':('S',),'hc_sr501':('OUT',),'hc_sr04':('TRIG',),'ir_flame_module':('DO',),
    'hw484_optional':('D0',),'dht22_bare':('2',),'sg90_external':('SIG',),'relay_5v_3v3_input':('IN',),
}
INPUT_ONLY = {34,35,36,39}
USABLE_GPIO = {int(key[4:]) for key in BOARD_PIN if key.startswith('GPIO')}
OUTPUT_SIGNALS = {('hc_sr04','TRIG'),('sg90_external','SIG'),('relay_5v_3v3_input','IN'),('dht22_bare','2')}


class Wiring:
    def __init__(self):
        self.parts = []
        self.nets = defaultdict(list)
        self.assigned = {}
        self.gpios = set()
        self.counts = defaultdict(int)
        self.notes = []

    def component(self, part, prefix, section, value=''):
        self.counts[prefix]+=1
        ref = f'{prefix}{self.counts[prefix]}'
        self.parts.append(dict(ref=ref,part=part,section=section,value=value))
        return ref

    def connect(self, net, *terminals):
        for terminal in terminals:
            if terminal in self.assigned and self.assigned[terminal]!=net:
                raise ValueError(f'{terminal} is assigned to two different nets.')
            if terminal not in self.assigned:
                self.nets[net].append(terminal)
                self.assigned[terminal] = net

    def gpio(self, board, number, output=False):
        number = int(number)
        if number not in USABLE_GPIO or (output and number in INPUT_ONLY):
            raise ValueError(f'GPIO{number} cannot be used in the requested direction on this DevKit.')
        if number in self.gpios:
            raise ValueError(f'GPIO{number} is assigned more than once.')
        self.gpios.add(number)
        net = f'GPIO{number}'
        self.connect(net,f'{board}.{BOARD_PIN[net]}')
        return net


def rail(value):
    value = re.sub(r'\s*V$', ' V',value,flags=re.I).lower()
    return RAILS.get(value.replace('+','',1),RAILS.get(value))


def gpio_link(wiring, board, part, ref, terminal, number):
    net = wiring.gpio(board,number,(part,terminal) in OUTPUT_SIGNALS)
    wiring.connect(net,f'{ref}.{terminal}')
    return net


def parse_simple(wiring, board, part, ref, body):
    ports = PORTS.get(part,{})
    directs = {}
    for m in LINK.finditer(body):
        terminal = ports.get(m[1].upper(),m[1].upper())
        valid = EXPECTED_POWER.get(part,{}).keys() | set(SIGNALS.get(part,()))
        if terminal not in valid:
            raise ValueError(f'{ref}.{terminal} has an unexpected direct connection.')
        if terminal in directs:
            raise ValueError(f'{ref}.{terminal} is specified more than once.')
        if m[3]:
            if terminal not in SIGNALS.get(part,()):
                raise ValueError(f'{ref}.{terminal} must connect to its supply or ground.')
            directs[terminal] = gpio_link(wiring,board,part,ref,terminal,m[3])
        else:
            net = rail(m[2])
            if EXPECTED_POWER.get(part,{}).get(terminal)!=net:
                raise ValueError(f'{ref}.{terminal} has an invalid rail or direct signal connection.')
            wiring.connect(net,f'{ref}.{terminal}')
            directs[terminal] = net
    leftover = LINK.sub('',body)
    if re.search(r'\b(?:GPIO\s*\d+|(?:ECHO|AO|DO|TRIG|DATA|OUT|VCC|GND)\s+(?:to|→))',leftover,re.I):
        raise ValueError(f'{ref} has a wiring instruction that could not be resolved.')
    required = EXPECTED_POWER.get(part,{}).keys() | set(SIGNALS.get(part,()))
    if required - directs.keys():
        raise ValueError(f'Specify the connections for {ref}: {", ".join(sorted(required-directs.keys()))}.')
    return directs


def divider(wiring, board, part, ref, body, section):
    match = DIVIDER.search(body)
    expected = 'ECHO' if part=='hc_sr04' else 'AO'
    if not match or match[1].upper()!=expected or match[3]!=match[5]:
        raise ValueError(f'{ref}.{expected} needs an explicit two-resistor divider and one GPIO junction.')
    rtop, rbottom = float(match[2]),float(match[4])
    if not 0<rtop<=100 or not 0<rbottom<=100 or 5.25*rbottom/(rtop+rbottom)>3.3:
        raise ValueError(f'{ref}.{expected} divider exceeds 3.3 V with a 5.25 V input or has invalid resistor values.')
    upper = wiring.component('resistor','R',section,f'{rtop:g} kohm')
    lower = wiring.component('resistor','R',section,f'{rbottom:g} kohm')
    net = wiring.gpio(board,match[3])
    wiring.connect(f'{ref}_{expected}_RAW',f'{ref}.{expected}',f'{upper}.1')
    wiring.connect(net,f'{upper}.2',f'{lower}.1')
    wiring.connect('GND',f'{lower}.2')
    return DIVIDER.sub('',body)


def lcd_block(wiring, board, text):
    lcd = wiring.component('lcd1602_i2c_5v','DS','I²C LCD')
    shifter = wiring.component('i2c_shifter_2ch','U','I²C LCD')
    power = ('lcd vcc to 5 v','lcd gnd to common gnd','lv to 3v3','hv to 5 v','gnd to common gnd')
    if not all(item in text.lower() for item in power):
        raise ValueError('Specify both voltage-domain supplies, LCD power and common I²C ground.')
    wiring.connect('P3V3',f'{shifter}.LV')
    wiring.connect('EXT5V',f'{shifter}.HV',f'{lcd}.VCC')
    wiring.connect('GND',f'{shifter}.GND',f'{lcd}.GND')
    for signal in ('SDA','SCL'):
        channel = re.search(i2c_channel(signal),text,re.I)
        if not channel or channel[2]!=channel[3]:
            raise ValueError(f'Specify both ends of the same bidirectional level shifter channel for {signal}.')
        net = wiring.gpio(board,channel[1],output=True)
        wiring.connect(net,f'{shifter}.LV{channel[2]}')
        wiring.connect(f'I2C_{signal}_5V',f'{shifter}.HV{channel[2]}',f'{lcd}.{signal}')
    wiring.notes.append('I²C uses pull-ups to the respective rail on each side. Verify the shifter and backpack pull-ups before adding any.')


def i2c_channel(signal):
    return rf'GPIO\s*(\d+)\s*\(\s*{signal}\s*\)\s*(?:→|->|to)\s*LV([12])\s*\.\s*HV([12])\s*(?:→|->|to)\s*LCD\s+{signal}\b'


def output_accessories(wiring, board, part, ref, body):
    text = body.lower()
    if part=='sg90_external':
        if not all(phrase in text for phrase in ('red to an external supply','voltage rating','brown/black to common gnd')):
            raise ValueError('Specify SG90 rated external supply and common ground.')
        supply = wiring.component('rated_supply','PS','Outputs','SG90 rated voltage')
        wiring.connect('SERVO_V',f'{supply}.+',f'{ref}.VCC')
        wiring.connect('GND',f'{supply}.-',f'{ref}.GND')
        return body.replace('brown/black to common GND','')
    if part=='relay_5v_3v3_input':
        if not all(phrase in text for phrase in ('3.3 v-compatible','active-low','battery positive to com',
                                                  'no to test lamp positive','lamp negative to battery negative','nc open')):
            raise ValueError('Specify relay input compatibility, polarity and the complete isolated low-voltage contact circuit.')
        battery = wiring.component('isolated_battery','BT','Relay','Match test lamp rating')
        lamp = wiring.component('lamp_bulb','L','Relay','Low-voltage test lamp')
        wiring.connect('BAT_PLUS',f'{battery}.+',f'{ref}.COM')
        wiring.connect('LAMP_PLUS',f'{ref}.NO',f'{lamp}.1')
        wiring.connect('BAT_MINUS',f'{battery}.-',f'{lamp}.2')
        wiring.notes.append('Relay input is active-low and must accept 3.3 V logic without feeding 5 V into GPIO. NC stays open.')
        return body
    if part=='buzzer_bare':
        match = re.search(GPIO+r'\s+controls\s+a\s+transistor\s+driver',body,re.I)
        if not match or not all(phrase in text for phrase in ('rated supply voltage','common gnd','active-high','if it is magnetic')):
            raise ValueError('Specify the buzzer driver GPIO, rated supply, ground, active-high polarity and conditional flyback diode.')
        supply = wiring.component('rated_supply','PS','Buzzer','Buzzer rated voltage')
        mosfet = wiring.component('nmos','Q','Buzzer','3.3 V logic-level NMOS')
        gate = wiring.component('resistor','R','Buzzer','100 ohm')
        pull = wiring.component('resistor','R','Buzzer','100 kohm')
        diode = wiring.component('diode','D','Buzzer','Fit for magnetic buzzer')
        wiring.connect(wiring.gpio(board,match[1],output=True),f'{gate}.1')
        wiring.connect('BUZ_GATE',f'{gate}.2',f'{pull}.1',f'{mosfet}.G')
        wiring.connect('BUZ_SWITCH',f'{ref}.-',f'{mosfet}.D',f'{diode}.A')
        wiring.connect('BUZ_V',f'{supply}.+',f'{ref}.+',f'{diode}.K')
        wiring.connect('GND',f'{supply}.-',f'{mosfet}.S',f'{pull}.2')
        wiring.notes.append('Buzzer driver is active-high. Select a logic-level NMOS specified at 2.5–3.3 V gate drive. Fit D1 for a magnetic buzzer only.')
    return body


def parse_wiring_brief(prompt):
    if not BOARD.search(prompt):
        return None
    prompt = prompt.replace('−','-')
    flat = re.sub(r'[ \t\n]+',' ',prompt).strip()
    headers = []
    for match in BLOCK.finditer(prompt):
        header = match[1].strip()
        for pattern, part, prefix, section in MODULES:
            if re.fullmatch(pattern,header,re.I):
                headers.append((match,part,prefix,section))
                break
        else:
            if part := classify_heading(header):
                _,_,prefix,section=next(module for module in MODULES if module[1]==part)
                headers.append((match,part,prefix,section))
            elif re.match(r'^\s*\d+[.)]\s+',match[0]) and not re.fullmatch(r'.*lcd.*backpack.*',header,re.I):
                raise ValueError(f'Unknown module or wiring instruction: {header}.')
    has_lcd = bool(re.search(r'\bLCD\s+VCC\b',prompt,re.I))
    if not headers and not has_lcd:
        return None
    lower = flat.lower()
    if not all(re.search(pattern,lower) for pattern in (
            r'(?:through|via)\s+usb',r'(?:separate|external)\s+regulated\s+5\s*v',
            r'(?:separate|isolated)\s+from\s+(?:the\s+)?esp32\s+vin/5v',
            r'common\s+gnd',r'(?:3v3|3\.3\s*v)\s+pin')):
        raise ValueError('Specify USB board power, a separate regulated 5 V rail, 3V3 and common ground. Keep 5 V away from VIN/5V.')
    if re.search(r'(?:connect|tie|bridge|wire)\s+(?:the\s+)?(?:external\s+)?(?:\+?5\s*v|vin/5v)\s+(?:rail\s+)?to\s+(?:the\s+)?(?:esp32\s+)?(?:vin/5v|5\s*v|GPIO)',lower,re.I):
        raise ValueError('The external 5 V supply may share GND with the USB-powered board only.')
    wiring = Wiring()
    board = wiring.component('esp32_devkitc_v4','A','Controller','ESP32-WROOM-32 · USB power')
    external = wiring.component('dc_source','PS','Power','5 V')
    wiring.connect('P3V3',f'{board}.{BOARD_PIN["3V3"]}')
    wiring.connect('EXT5V',f'{external}.+')
    wiring.connect('GND',f'{board}.{BOARD_PIN["GND"]}',f'{external}.-')
    wiring.notes.extend([
        'Board header positions follow Espressif DevKitC V4, 2 × 19 pins. Verify your board silkscreen if it is a different DevKit revision.',
        'USB powers the board. External regulated +5 V remains separate from the board VIN/5V pin. Grounds are common except the isolated relay battery loop.',
    ])
    cuts = [m.start() for m in re.finditer(r'^\s*(?:\d+[.)]\s+|POWER\b|SENSORS\b|I2C LCD\b|OUTPUTS\b|SCHEMATIC CHECKS\b)',prompt,re.M)]
    cuts.extend(match.start() for match, *_ in headers)
    for match,part,prefix,section in headers:
        end = min((position for position in cuts if position>=match.end()),default=len(prompt))
        if part=='water_level_analog':
            wiring.notes.append('Use a water module rated for 3.3 V with the marked S/+/- interface. The 5 V KS0048 reference does not confirm 3.3 V operation.')
        body = re.sub(r'\s+',' ',prompt[match.end():end]).strip()
        section = (match[1].strip() if part in {'hc_sr04','mq6_module','dht22_bare'} else section)
        ref = wiring.component(part,prefix,section,match[1].strip() if part=='hc_sr04' else '')
        if part in {'hc_sr04','mq6_module'}:
            body = divider(wiring,board,part,ref,body,section)
        if part=='hw484_optional':
            if not all(phrase in body.lower() for phrase in ('optional','only if','3.3 v','disabled by default','unconfirmed')):
                raise ValueError('The unconfirmed HW-484 requires explicit 3.3 V compatibility and optional/default-off instructions.')
            wiring.notes.append('HW-484 is optional and disabled by default. Fit only after identifying the module and confirming 3.3 V supply and output compatibility.')
        if part in {'sg90_external','relay_5v_3v3_input','buzzer_bare'}:
            body = output_accessories(wiring,board,part,ref,body)
        pull = PULLUP.search(body) if part=='dht22_bare' else None
        if part!='buzzer_bare':
            directs = parse_simple(wiring,board,part,ref,PULLUP.sub('',body) if pull else body)
        if part=='dht22_bare':
            if not pull or pull[2].lower()!='data' or not 0<float(pull[1])<=100:
                raise ValueError('Specify a positive DHT22 DATA pull-up resistance to 3V3.')
            resistor = wiring.component('resistor','R',section,f'{float(pull[1]):g} kohm')
            wiring.connect('P3V3',f'{resistor}.1')
            wiring.connect(directs['2'],f'{resistor}.2')
    if has_lcd:
        lcd_block(wiring,board,flat)
    if len(wiring.nets['EXT5V'])==1:
        wiring.nets['GND'].remove(f'{external}.-')
        wiring.parts = [c for c in wiring.parts if c['ref']!=external]
    for name in tuple(wiring.nets):
        if len(wiring.nets[name])==1:
            if name in {'P3V3','EXT5V'}:
                del wiring.nets[name]
            else:
                raise ValueError(f'Net {name} has only one assigned terminal.')
    return Design(title='ESP32 DevKitC low-voltage wiring', components=wiring.parts,
                  nets=[dict(name=name,pins=pins) for name,pins in wiring.nets.items()],
                  notes=wiring.notes, presentation='wiring')

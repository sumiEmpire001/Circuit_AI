"""Compile lists of classic Nano peripherals into a pin-constrained graph."""
from collections import Counter
from dataclasses import dataclass
import re

from app.controller_parts import KIT_ANALOG
from app.design import Design

# Only consume complete, supported clauses. Never mine a few known part names
# out of a longer request that might specify another device or wiring condition.
BOARD = re.compile(r'\b(?:classic )?(?:5v )?(?:arduino )?nano(?: classic)?(?: 5v)?\b')
PIN = r'(?:\s*(?:on|to|at|=|->|:)?\s*([ad]\d+))?'
RES = r'(\d+(?:\.\d+)?)\s*(k)?\s*(?:ohms?)?\s*resistor'
LED = r'(red|green|yellow|blue|white|amber) led'
ANALOG = {'water':'water_level_analog', **{key:key for key in KIT_ANALOG}}
ANALOG_INPUTS = {*ANALOG,'temp','temp_tab','marked'}
CLAUSES = {
    **{key:r'(?:keyestudio )?ks0349 '+description+r'(?: sensor)?(?: module)?(?: s)?'+PIN
       for key,description in KIT_ANALOG.items()},
    'marked': r'custom 5v analog sensor ([a-z][a-z0-9_-]{0,22}) with vcc gnd (?:and )?ao(?: pins)?'+PIN,
    'temp_tab': r'lm35dt(?: temperature sensor)?(?: vout)?'+PIN,
    'water': r'(?:(?:keyestudio )?ks0048(?: water sensor)?|analog water(?: level)? sensor|water level sensor|water sensor with s plus minus pins)(?: module)?(?: s| ao)?'+PIN,
    'temp': r'lm35dz(?: temperature sensor)?(?: vout)?'+PIN,
    'range': r'hc[ -]?sr04(?: ultrasonic)?(?: sensor)?(?: trig(?:ger)?'+PIN+r' (?:and )?echo'+PIN+r')?',
    'lcd': r'(?:(?:16x2|1602) i2c lcd|i2c (?:16x2 |1602 )?lcd(?: 16x2)?)(?: module)?'
           r'(?: (?:on )?(?:a4 sda and a5 scl|sda (?:to |on )?a4 and scl (?:to |on )?a5))?',
    'buzz': r'(?:5v )?active[ -]high (?:active )?buzzer module with (?:a )?(?:built-in )?driver(?: sig)?'+PIN,
    'button': r'(?:normally open )?(?:push ?button|button)(?: between)?'+PIN+
              r'(?: (?:and|to) (?:ground|gnd))?(?: (?:with|using) (?:internal pull[ -]?up|input_pullup))?',
    'indicator': LED+PIN+r' (?:with|via|through) (?:a )?'+RES+r'(?: to (?:ground|gnd))?',
    'series': r'(d\d+) (?:through|via) '+RES.replace('resistor','(?:resistor )?')+
              r'to '+LED+r' anode cathode to (?:gnd|ground)',
}
RULES = [(kind,re.compile(pattern+r'(?= |$)')) for kind,pattern in CLAUSES.items()]
FILLER = re.compile(
    r'(?:please|draw|generate|design|make|create|build|wire|connect|use|using|with|and|plus|to|for|an?|the|'
    r'parts|components|schematic|diagram|circuit|project|via usb|usb[ -]powered|usb power|'
    r'(?:tank|water level|temperature|distance|water detection|parking|water) (?:alarm|monitor|indicator)|'
    r'(?:all module share )?5v and (?:common )?(?:ground|gnd)|common ground)(?= |$)')
TASK = re.compile(r'(?:display|show|measure|monitor) (?:temperature|distance|water level)'
                  r'(?: and (?:temperature|distance|water level))?'
                  r'(?: and (?:beep|light the led) when (?:hot|full|wet|dry|cold|empty|near))?$')


@dataclass
class Branch:
    kind: str
    pins: list
    color: str = ''
    value: str = ''


def read_branches(text):
    branches = []
    task = ''
    while text:
        if TASK.fullmatch(text):
            task = text
            break
        if match := FILLER.match(text):
            text = text[match.end():].strip()
            continue
        count = 1
        if quantity := re.match(r'(\d{1,3})\s*x? ', text):
            count = int(quantity[1])
            if not 1<=count<=11:
                raise ValueError('Check the device count against the available Nano pins.')
            text = text[quantity.end():]
        for kind, rule in RULES:
            if match := rule.match(text):
                break
        else:
            raise ValueError(f'Check the Nano part or connection near “{text[:65]}”. '
                             'Give the exact 5 V module and signal pin. LEDs need a series resistor. '
                             'For other connections use component and net lines.')
        if kind=='marked':
            branch = Branch(kind,[match[2]],value=match[1].upper())
        elif kind in ('series','indicator'):
            if kind=='series':
                pin,amount,k,color = match.groups()
            else:
                color,pin,amount,k = match.groups()
            resistance = float(amount)*(1000 if k else 1)
            if not 220 <= resistance <= 10000:
                raise ValueError('Review the LED series resistance. Supported range is 220 Ω to 10 kΩ.')
            branch = Branch('indicator',[pin],color.title(),f'{resistance:g} ohm')
        else:
            branch = Branch(kind,list(match.groups()))
        if count>1 and any(branch.pins):
            raise ValueError('List each device separately when assigning specific pins.')
        for _ in range(count):
            branches.append(Branch(branch.kind,branch.pins.copy(),branch.color,branch.value))
        text = text[match.end():].strip()
    if not branches:
        raise ValueError('List the modules to attach to the classic Nano.')
    kinds = Counter(b.kind for b in branches)
    kinds['temp'] += kinds['temp_tab']+kinds['ks0349_temperature']
    if kinds['lcd']>1:
        raise ValueError('Multiple LCDs need distinct verified I2C addresses.')
    for phrase,kind in [('temperature','temp'),('distance','range'),('water level','water'),
                        ('beep','buzz'),('light the led','indicator'),('display','lcd'),('show','lcd')]:
        if phrase in task and not kinds[kind]:
            raise ValueError(f'Check the missing device for “{phrase}”.')
    return branches, task


def assign(branches):
    pools = {'A':[f'A{i}' for i in range(8)],'D':[f'D{i}' for i in range(2,13)]}
    used = set()
    for b in branches:
        if b.kind=='lcd':
            b.pins = ['A4','A5']
        family = 'A' if b.kind in ANALOG_INPUTS or b.kind=='lcd' else 'D'
        for i,pin in enumerate(b.pins):
            if not pin:
                continue
            pin = pin.upper()
            if pin not in pools[family]:
                raise ValueError(f'Check {pin} for {b.kind}. Select from {", ".join(pools[family])}.')
            if pin in used:
                raise ValueError(f'Nano pin {pin} is already assigned. A4 and A5 are reserved when using I2C.')
            b.pins[i] = pin
            used.add(pin)
    chosen = []
    for b in branches:
        pool = pools['A' if b.kind in ANALOG_INPUTS else 'D']
        for i,pin in enumerate(b.pins):
            if pin:
                continue
            free = next((p for p in pool if p not in used),None)
            if not free:
                raise ValueError(f'No free {pool[0][0]} pins for {b.kind}. Reduce devices or specify an expansion interface.')
            b.pins[i] = free
            used.add(free)
            chosen.append(f'{b.kind} {free}')
    return chosen


def compile_graph(branches,task):
    chosen = assign(branches)
    counts = Counter()
    parts = []
    custom = {}
    rails = {'5V':['U1.5V'],'GND':['U1.GND']}
    signals = {}
    notes = ['Classic 5 V Nano on USB. Check total current, module ratings and marked terminals before powering. '
             'Only connected Nano headers are shown. Matching power labels are connected.']
    if chosen:
        notes.append('Automatically selected Nano pins — '+', '.join(chosen)+'.')
    if any(b.kind=='range' for b in branches):
        notes.append('Trigger one ultrasonic module at a time. Allow the previous echo to decay.')
    if any(b.kind=='indicator' for b in branches):
        notes.append('LED A is the anode, K is the cathode. Check per-pin and total output current.')
    if task:
        notes.append('Firmware requirement — '+task+'. Configure thresholds in software.')

    # Sort peripherals by their actual header signals, keeping reference
    # numbers in prompt order. Group each LED with its own resistor.
    sides = {'A':[], 'D':[]}
    for index,b in enumerate(branches):
        sides[b.pins[0][0]].append((int(b.pins[0][1:]),index))
    row = {}
    height = max(map(len,sides.values()))
    for side,items in sides.items():
        for rank,(_,index) in enumerate(sorted(items)):
            row[index] = 120+185*rank+92*(height-len(items))
    center = 590 if sides['A'] else 180

    def add(prefix,part,x,y,value='',supply=None,ground='GND'):
        counts[prefix] += 1
        ref = f'{prefix}{counts[prefix]}'
        parts.append(dict(part=part,ref=ref,value=value,position=dict(x=x,y=y)))
        if supply:
            rails['5V'].append(f'{ref}.{supply}')
        if ground:
            rails['GND'].append(f'{ref}.{ground}')
        return ref

    add('U','arduino_nano_classic',center,120+max(0,92*(height-1)-10*height),'USB powered',ground=None)
    for index,b in enumerate(branches):
        left,right,y = 180,center+410,row[index]
        if b.kind in ANALOG:
            ref = add('S',ANALOG[b.kind],left,y,supply='+',ground='-')
            pins = ['S']
        elif b.kind=='marked':
            custom['user_analog_5v'] = dict(name='User 5 V analog module',
                pins={'VCC':'power_in','GND':'ground','AO':'output'},required=['VCC','GND','AO'])
            ref = add('S','user_analog_5v',left,y,b.value,supply='VCC')
            pins = ['AO']
        elif b.kind=='temp':
            ref = add('S','lm35dz',left,y,supply='1',ground='3')
            pins = ['2']
        elif b.kind=='temp_tab':
            ref = add('S','lm35dt',left,y,supply='1',ground='2')
            pins = ['3']
        elif b.kind=='range':
            ref = add('S','hc_sr04',right,y,supply='VCC')
            pins = ['TRIG','ECHO']
        elif b.kind=='lcd':
            ref = add('LCD','lcd1602_i2c_5v',left,y,supply='VCC')
            pins = ['SDA','SCL']
            notes.append('Verify the 5 V 1602 backpack address and I2C pull-ups.')
        elif b.kind=='button':
            ref = add('SW','pushbutton',right,y,ground='2')
            pins = ['1']
            notes.append(f'Enable INPUT_PULLUP on {b.pins[0]}. Pressed reads LOW.')
        elif b.kind=='buzz':
            ref = add('BZ','active_buzzer_5v',right,y,'Active HIGH',supply='VCC')
            pins = ['SIG']
        elif b.kind=='indicator':
            ref = add('R','resistor',right,y,b.value,ground=None)
            led = add('D','led',right+345,y,b.color,ground='K')
            signals[led+'_A'] = [ref+'.2',led+'.A']
            pins = ['1']
        else:
            raise ValueError('Unsupported Nano module.')
        for pin,terminal in zip(b.pins,pins,strict=True):
            role = {'indicator':'LED','button':'BTN','temp':'TEMP','temp_tab':'TEMP'}.get(b.kind,terminal)
            signals[pin+'_'+role] = ['U1.'+pin,ref+'.'+terminal]
    if len(rails['5V'])==1:
        raise ValueError('Include a powered sensor or display, or specify the supply in a pin-level netlist.')
    if custom:
        notes.append('User-declared sensor interface only. Verify the marked VCC, GND and AO pins, '
                     '5 V supply compatibility and 0–5 V analog output against the actual module.')
    return Design(title='Classic Nano · sensor interfaces',components=parts,notes=notes,custom_parts=custom,
                  nets=[dict(name=name,pins=ps,label_only=True if name in rails else None)
                        for name,ps in {**rails,**signals}.items()])


def parse_nano_modules(prompt):
    text = prompt.lower().replace('²','2').replace('×','x').replace('ω',' ohm').replace('→','->')
    if not re.search(r'\bnano\b',text) or re.search(r'\b(?:net|component)\s+\w+\b|\w+\.\w+\s+to\b',text):
        return None
    text = re.sub(r'\b5\s*v(?:olts?)?\b','5v',text)
    text = re.sub(r'\b(\d+)\s*(?:ohms?|ω)\s+(?:series )?resistor\s+(?:for|with)\s+(?:a )?'+LED,
                  r'\2 led via \1 ohm resistor',text)
    text = re.sub(r'\b'+LED+r'[, ]+(?:a )?(\d+)\s*ohms? resistor\b',
                  r'\1 led via \2 ohm resistor',text)
    text = re.sub(r'(?m)^\s*(?:\d+[.)]|[-•])\s+', '', text)
    text = re.sub(r'\bs,?\s*\+,?\s*(?:and )?[-−]\s+pins', 's plus minus pins', text)
    text = re.sub(r'\b(two|three|four|five|six|seven|eight)\b',
                  lambda m: str('zero one two three four five six seven eight'.split().index(m[1])), text)
    text = re.sub(r'\b(sensors|modules|buttons|pushbuttons)\b',lambda m:m[1][:-1],text)
    text = re.sub(r'\b(?:three-pin |3-pin )?analog water sensor module with s plus minus pins', 'analog water sensor',text)
    text = re.sub(r'[,;:+]|\.(?!\d)|\s+', ' ',text)
    text = ' '.join(text.split())
    if re.search(r'\b(?:nano (?:every|esp32|33|ble|r4|rp2040)|3\.3v|3v3|12v)\b',text):
        raise ValueError('Choose a classic USB-powered 5 V Nano and compatible modules. Other versions need a verified pinout.')
    if not BOARD.search(text):
        return None
    if not re.search(r'\b(?:classic|5v|arduino nano)\b',BOARD.search(text)[0]):
        raise ValueError('Confirm a classic 5 V Arduino Nano and the module voltages.')
    if len(BOARD.findall(text))!=1 or re.search(r'\b\d+\s*x? $',text[:BOARD.search(text).start()]):
        raise ValueError('Use one Nano per module list. Describe multi-board links in a pin-level netlist.')
    text = BOARD.sub('',text,count=1)
    branches,task = read_branches(' '.join(text.split()))
    return compile_graph(branches,task)

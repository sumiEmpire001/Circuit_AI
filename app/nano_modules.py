"""Compile lists of classic Nano and Uno R3 peripherals into a pin-constrained graph."""
from collections import Counter
from dataclasses import dataclass
import re

from app.controller_parts import KIT_ANALOG
from app.design import Design

# Only consume complete, supported clauses. Never mine a few known part names
# out of a longer request that might specify another device or wiring condition.
BOARD = re.compile(r'\b(?:classic )?(?:5v )?(?:arduino )?nano(?: classic)?(?: 5v)?\b')
UNO = re.compile(r'\b(?:arduino )?uno r3\b')
DISPLAYS = {'lcd':'lcd1602_i2c_5v','ks0061':'ks0061'}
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
    'ks0061': r'(?:keyestudio )?ks0061(?: lcd| display)?'
              r'(?: (?:on |to )?(?:a4 sda and a5 scl|sda (?:to |on )?a4 and scl (?:to |on )?a5))?',
    'kit_buzz': r'(?:keyestudio )?ks0349 active buzzer(?: module)?(?: s)?'+PIN,
    'buzz': r'(?:5v )?active[ -]high (?:active )?buzzer module with (?:a )?(?:built-in )?driver(?: sig)?'+PIN,
    'button': r'(?:normally open )?(?:push ?button|button)(?: between)?'+PIN+
              r'(?: (?:and|to) (?:ground|gnd))?(?: (?:with|using) (?:internal pull[ -]?up|input_pullup))?',
    'indicator': LED+PIN+r' (?:with|via|through) (?:a )?'+RES+r'(?: to (?:ground|gnd))?',
    'series': r'(d\d+) (?:through|via) '+RES.replace('resistor','(?:resistor )?')+
              r'to '+LED+r' anode cathode to (?:gnd|ground)',
}
RULES = [(kind,re.compile(pattern+r'(?= |$)')) for kind,pattern in CLAUSES.items()]
FILLER = re.compile(
    r'(?:i need|please|draw|generate|design|make|create|build|wire|connect|use|using|with|and|plus|to|for|an?|the|'
    r'parts|components|schematic|diagram|circuit|project|(?:on|via|powered by) usb|usb[ -]powered|usb power|'
    r'(?:all module share )?5v and (?:common )?(?:ground|gnd)|common ground)(?= |$)')
MEASURES = {
    'distance':{'range'}, 'temperature':{'temp','temp_tab','ks0349_temperature'},
    'water level':{'water'}, 'soil moisture':{'ks0349_soil'}, 'noise':{'ks0349_sound'},
    'light':{'ks0349_photocell'}, 'parking':{'range'}, 'tank':{'range','water'},
    'water detection':{'water'}, 'water':{'water'},
}
SUBJECT = '(?:'+'|'.join(MEASURES)+')'
PURPOSE = re.compile(rf'\b(?:{SUBJECT} (?:alarm|monitor|meter|indicator)|'
                     rf'(?:display|show|measure|monitor) {SUBJECT}(?: and {SUBJECT})?)(?= |$)')
ACTION = re.compile(r'\b(?:beep|light the led) when (?:hot|full|wet|dry|cold|empty|near)(?= |$)')


def extract_goals(text):
    goals = []
    def keep(match):
        goals.append((match.start(),match[0]))
        return ' '*len(match[0])
    text = PURPOSE.sub(keep,ACTION.sub(keep,text))
    return ' '.join(text.split()), [goal for _,goal in sorted(goals)]


def validate_goals(branches, goals):
    kinds = {b.kind for b in branches}
    if sum(b.kind in DISPLAYS for b in branches)>1:
        raise ValueError('Multiple LCDs need distinct verified I2C addresses.')
    for goal in goals:
        for subject in re.findall(SUBJECT,goal.removeprefix('light the led')):
            if not kinds & MEASURES[subject]:
                raise ValueError(f'Check the missing sensor for “{subject}”.')
        if goal.startswith(('display ','show ')) and not kinds.intersection(DISPLAYS):
            raise ValueError('Specify an LCD for the requested display.')
        if goal.endswith(' alarm') and not kinds & {'buzz','kit_buzz','indicator'}:
            raise ValueError('Specify an indicator or a driven buzzer for the alarm.')
        if goal.startswith('beep') and not kinds & {'buzz','kit_buzz'}:
            raise ValueError('Specify a compatible active buzzer module.')
        if goal.startswith('light the led') and 'indicator' not in kinds:
            raise ValueError('Specify an LED and series resistor.')
        if goal.endswith((' hot',' cold')) and not kinds & MEASURES['temperature']:
            raise ValueError('Specify a temperature sensor.')
        if goal.endswith((' wet',' dry')) and not kinds & {'water','ks0349_soil'}:
            raise ValueError('Specify a water or moisture sensor.')
        if goal.endswith((' full',' empty',' near')) and not kinds & {'range','water'}:
            raise ValueError('Specify a distance or level sensor.')


@dataclass
class Branch:
    kind: str
    pins: list
    color: str = ''
    value: str = ''


def read_branches(text):
    branches = []
    text,goals = extract_goals(text)
    # Delimit prefix assignments so a preceding sensor cannot consume the next pin.
    text = re.sub(r'\b([ad]\d+ (?:reads|drives) )', r'@\1', text)
    while text:
        if match := FILLER.match(text):
            text = text[match.end():].strip()
            continue
        prefix = re.match(r'@([ad]\d+) (reads|drives) (?:the )?',text)
        if prefix:
            text = text[prefix.end():]
        count = 1
        if quantity := re.match(r'(\d{1,3})\s*x? ', text):
            count = int(quantity[1])
            if not 1<=count<=11:
                raise ValueError('Check the device count against the available board pins.')
            text = text[quantity.end():]
        for kind, rule in RULES:
            if match := rule.match(text):
                break
        else:
            raise ValueError(f'Check the part or connection near “{text[:65]}”. '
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
        if prefix:
            output = kind in {'indicator','buzz','kit_buzz'}
            if len(branch.pins)!=1 or any(branch.pins) or output!=(prefix[2]=='drives'):
                raise ValueError('Specify one pin per signal and check the input or output direction.')
            branch.pins = [prefix[1]]
        if count>1 and any(branch.pins):
            raise ValueError('List each device separately when assigning specific pins.')
        for _ in range(count):
            branches.append(Branch(branch.kind,branch.pins.copy(),branch.color,branch.value))
        text = text[match.end():].strip()
    if not branches:
        raise ValueError('List the modules to attach to the board.')
    validate_goals(branches,goals)
    return branches, '. '.join(dict.fromkeys(goals))


def assign(branches,uno=False):
    pools = {'A':[f'A{i}' for i in range(6 if uno else 8)],'D':[f'D{i}' for i in range(2,13)]}
    used = set()
    for b in branches:
        if b.kind in DISPLAYS:
            b.pins = ['A4','A5']
        family = 'A' if b.kind in ANALOG_INPUTS or b.kind in DISPLAYS else 'D'
        for i,pin in enumerate(b.pins):
            if not pin:
                continue
            pin = pin.upper()
            if pin not in pools[family]:
                raise ValueError(f'Check {pin} for {b.kind}. Select from {", ".join(pools[family])}.')
            if pin in used:
                raise ValueError(f'Board pin {pin} is already assigned. A4 and A5 are reserved when using I2C.')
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


def compile_graph(branches,task,uno=False):
    chosen = assign(branches,uno)
    board = 'Arduino Uno R3' if uno else 'Classic Nano'
    counts = Counter()
    parts = []
    custom = {}
    rails = {'5V':['U1.5V'],'GND':['U1.GND']}
    signals = {}
    notes = [f'{board} on USB (5 V). Check total current, module ratings and marked terminals before powering. '
             'Only connected board headers are shown. Matching power labels are connected.']
    if chosen:
        notes.append('Automatically selected board pins — '+', '.join(chosen)+'.')
    if any(b.kind=='water' for b in branches):
        notes.append('Use a 5 V analog water module marked S, + and −. S goes to the ADC. Do not substitute a digital-only moisture switch.')
    if any(b.kind=='temp_tab' for b in branches):
        notes.append('LM35DT TO-220 has VOUT on pin 3. Pin 2 and the tab are ground.')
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

    add('U','uno_r3_usb' if uno else 'arduino_nano_classic',center,120+max(0,92*(height-1)-10*height),'USB powered',ground=None)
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
        elif b.kind in DISPLAYS:
            ref = add('LCD',DISPLAYS[b.kind],left,y,supply='VCC')
            pins = ['SDA','SCL']
            notes.append('Verify the 5 V 1602 backpack address and I2C pull-ups.')
        elif b.kind=='button':
            ref = add('SW','pushbutton',right,y,ground='2')
            pins = ['1']
            notes.append(f'Enable INPUT_PULLUP on {b.pins[0]}. Pressed reads LOW.')
        elif b.kind=='kit_buzz':
            ref = add('BZ','ks0349_buzzer',right,y,supply='+',ground='-')
            pins = ['S']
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
    return Design(title=board+' · sensor interfaces',components=parts,notes=notes,custom_parts=custom,
                  nets=[dict(name=name,pins=ps,label_only=True if name in rails else None)
                        for name,ps in {**rails,**signals}.items()])


def parse_nano_modules(prompt, *, infer=True):
    text = prompt.lower().replace('²','2').replace('×','x').replace('ω',' ohm').replace('→','->')
    uno = bool(UNO.search(text))
    if uno and not re.search(r'\b(?:ks\d+|lm35d[zt]|hc[ -]?sr04|analog water|water level|i2c lcd|1602 i2c)\b',text):
        return None
    if not (uno or BOARD.search(text)) or re.search(r'\b(?:net|component)\s+\w+\b|\w+\.\w+\s+to\b',text):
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
    board_match = UNO if uno else BOARD
    if uno and BOARD.search(text):
        raise ValueError('Specify inter-board wiring using pin-level connections.')
    if not uno and not re.search(r'\b(?:classic|5v|arduino nano)\b',BOARD.search(text)[0]):
        raise ValueError('Confirm a classic 5 V Arduino Nano and the module voltages.')
    if len(board_match.findall(text))!=1 or re.search(r'\b\d+\s*x? $',text[:board_match.search(text).start()]):
        raise ValueError('Use one controller per module list. Describe multi-board links in a pin-level netlist.')
    text = board_match.sub('',text,count=1)
    text = re.sub(r'\b(?:on|to) (?:an?|the)\s*$', '',text.strip())
    text = re.sub(r'\b(analog|digital) pin (\d+)\b',lambda m:m[1][0]+m[2],text)
    text = re.sub(r'\b(?:signal )?(?:goes to|connects to)\b','to',text)
    text = re.sub(r'\bsignal (?:on|to)\b','to',text)
    text = re.sub(r'\bled and (?:a )?(?=\d+ *(?:k?ohm|k))','led via ',text)
    try:
        branches,task = read_branches(' '.join(text.split()))
    except ValueError:
        from app.sensor_intent import interpret
        inferred = interpret(prompt) if infer else None
        if not inferred:
            raise
        canonical, inventory, original = inferred
        # Reparse the full inventory exactly once, including the board,
        # then apply the same sensor, LCD and pin checks as literal requests.
        design = parse_nano_modules(canonical+' using '+inventory, infer=False)
        if design is None:
            raise
        design.notes.append(f'Interpreted “{original}” as “{canonical}”. Check this goal before use.')
        return design
    return compile_graph(branches,task,uno)

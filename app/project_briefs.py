"""Classify supported project descriptions and bind signals to checked firmware constants."""
from functools import cache
import json
from pathlib import Path
import re

from app.controller_parts import BOARD_PIN
from app.design import Design, check_design


@cache
def model():
    return json.loads(Path(__file__).with_name('project_model.json').read_text())


BOARD = re.compile(r'\b(?:(?:arduino )?uno(?: r3)?|(?:classic )?esp32(?: devkitc(?: v4)?)?)\b')
COMMON = set("""please draw sketch build generate show give create design wire make diagram schematic
wiring the my a an me could can you i need want for on of with using uses use that project github repository repo circuitai
from demo example indicator indicators indicatordemo circuit board and to through via at as led leds
light showing decisions out range level temperature simulate simulated
driven counter quality in""".split())
# Require distinctive topic evidence, never select a project from 'pump' or 'sensor' alone.
TOPIC = {
    'accessible-doorbell':r'accessible (?:door ?bell|bell)|door ?bell (?:notification|accessibility)',
    'coldchain-recorder':r'cold ?chain|cold storage temperature',
    'energy-pulse-monitor':r'(?:energy|electricity) (?:meter )?pulse',
    'greenhouse-controller':r'green ?house (?:controller|temperature|pump)',
    'irrigation-scheduler':r'irrigation (?:scheduler|schedule|pump recommendation)|tank switch irrigation',
    'sensorfleet':r'sensor ?fleet',
    'water-level-watch':r'water level watch|ultrasonic (?:water )?tank|water tank level pump',
    'workshop-air-watch':r'workshop (?:air|ppm)|air quality workshop',
}
DESCRIPTION = {
    'accessible-doorbell':'Three LEDs indicate visual, haptic and audio events. No vibration motor or speaker.',
    'coldchain-recorder':'The knob simulates temperature. This is not a calibrated or safety-rated logger.',
    'energy-pulse-monitor':'Button pulses are simulated. Contact bounce may overcount. Never connect to mains.',
    'greenhouse-controller':'Two knobs simulate temperature and moisture. LEDs only, no fan or pump.',
    'irrigation-scheduler':'Simulated moisture. Closed tank switch means available. LED only, no pump.',
    'sensorfleet':'One synthetic soil reading and an out-of-range LED. No network hardware.',
    'water-level-watch':'Ultrasonic tank monitor with a pump recommendation LED only. No pump driver.',
    'workshop-air-watch':'The knob simulates PPM. No gas sensor or safety alarm.',
}


def recognize(text):
    tokens = set(text.split())
    scores = {name:sum(weight for word,weight in terms.items() if word in tokens)
              for name,terms in model()['weights'].items()}
    winner = max(scores,key=scores.get)
    matches = [name for name,pattern in TOPIC.items() if re.search(r'\b(?:'+pattern+r')\b',text)]
    if matches==[winner] and scores[winner]>0:
        return winner
    if not matches and BOARD.search(text):
        # For a description without the repository title require a clear
        # lead and more than one distinctive piece of project evidence.
        words = set(BOARD.sub(' ',text).replace(',',' ').split())
        if words - COMMON - set(model()['weights'][winner]) - {'leds','pump','indicator','switch','knob'}:
            return None
        runner_up = sorted(scores.values())[-2]
        distinctive = {w for w in words.intersection(model()['weights'][winner]) if w not in COMMON and
                       sum(w in terms for terms in model()['weights'].values())==1}
        evidence = words.intersection(model()['weights'][winner])-{'and','the','demo','for','with','on','a'}
        if (len(distinctive)>=2 or (distinctive and len(evidence)>=3)) and scores[winner]-runner_up>6:
            return winner
    if len(matches)>1:
        raise ValueError('Choose a single project or specify all interconnections.')


def read_project(prompt):
    text = ' '.join(prompt.lower().replace('Ω','ohm').replace('ω','ohm').strip(' .!?').split())
    text = re.sub(r'(?<=[a-z0-9])-(?=[a-z])',' ',text)
    for name in model()['profiles']:
        text = re.sub(r'\b'+name.replace('-','')+r'\b',name.replace('-',' '),text)
    if not (name:=recognize(text)):
        return None
    boards = BOARD.findall(text)
    if len(boards)!=1:
        raise ValueError('Choose Arduino Uno R3 or classic ESP32 DevKitC V4 for the project demo.')
    esp = 'esp32' in boards[0]
    mapping = model()['profiles'][name]['esp' if esp else 'uno']
    text = BOARD.sub(' ',text).replace(',',' ')
    # Only permit role and hardware words belonging to this project's own sketch.
    extra = {
        'accessible-doorbell':{'button','three','notifications'},
        'energy-pulse-monitor':{'button','pulses'},
        'irrigation-scheduler':{'switch','tank','soil','moisture'},
        'water-level-watch':{'ultrasonic','tank'},
        'greenhouse-controller':{'moisture'},
        'workshop-air-watch':{'ppm'},
    }
    text = ' '.join(text.split())
    cap = bool(re.search(r'\b100 nf (?:wiper capacitor|capacitor from the wiper to ground)\b',text))
    if re.search(r'\b(?:motor|relay|mains|actuator|speaker|solenoid|drive|directly|actual|real|without|not|instead|except|no)\b',text):
        raise ValueError('This project only supports the low-voltage indicator demo. Specify a verified driver and ratings for real loads.')
    if cap and not any(k.endswith('_POT') for k in mapping):
        raise ValueError('This demo has no potentiometer wiper.')
    if cap:
        text = re.sub(r'\b100 nf (?:wiper capacitor|capacitor from the wiper to ground)\b',' ',text)
    # Explicit pin claims must stay attached to their stated device.
    stated = text
    for key,number in mapping.items():
        if key.endswith('_POT'):
            device = r'(?:10 ?k(?:ohm)? )?(?:pot|potentiometer)'
            if sum(k.endswith('_POT') for k in mapping)>1:
                device = key.split('_')[0].lower()+' '+device
        elif key.endswith('_LED'):
            device = key.split('_')[0].lower()+' led'
        else:
            device = {'TANK_SWITCH':'tank switch','BUTTON_PIN':'button','PULSE_PIN':'pulse button',
                      'TRIGGER_PIN':'(?:trig|trigger)','ECHO_PIN':'echo'}[key]
        pin = 'gpio'+number if esp else number.lower() if number.startswith('A') else 'd'+number
        claims = re.compile(r'\b'+device+r'(?: (?:driven from|on|to|at) ((?:gpio|a|d) ?[0-9]+))?\b')
        for claim in claims.finditer(text):
            if claim[1] and claim[1].replace(' ','')!=pin:
                raise ValueError(f'{name} assigns {key} to {pin.upper()}. The request specifies {claim[1].upper()}. '
                                 'Confirm the firmware revision before changing the wiring.')
        text = claims.sub(' ',text,count=1)
    text = re.sub(r'\b470 ?ohm resistor\b',' ',text,count=1)
    allowed = COMMON | set(model()['weights'][name]) | extra.get(name,set())
    if set(text.split())-allowed or re.search(r'\b(?:pump|fan)\b',text) and not re.search(
            r'\b(?:leds?|lights|indicators?|recommendation|decisions)\b',stated):
        raise ValueError('This request differs from the firmware demo. Verify the board, pin assignments and extra hardware.')
    if re.search(r'\b(?:pump|fan) (?:on|with|and) (?:a |the )?(?:switch|button)\b',text):
        raise ValueError('The sketch drives indicator LEDs only.')
    return build(name,esp,mapping,cap)


def build(name,esp,mapping,cap):
    board = 'ESP32 DevKitC V4' if esp else 'Arduino Uno R3'
    parts,nets = [],[]
    rails = {'GND':['U1.J2_14' if esp else 'U1.GND'],
             'P3V3' if esp else '5V':['U1.J2_1' if esp else 'U1.5V']}
    supply = 'P3V3' if esp else '5V'
    notes = [DESCRIPTION[name],f'USB-powered {board}. Verify the exact board revision before use.',
             'Suggested values where unspecified: 470 ohm per low-current LED and 10 kohm linear pots. Check LED forward voltage.']
    def add(ref,part,value,x,y):
        parts.append(dict(ref=ref,part=part,value=value,position=dict(x=x,y=y)))
    def join(net,*pins):
        nets.append(dict(name=net,pins=list(pins)))
    def pin(key):
        n = mapping[key]
        return 'U1.'+(BOARD_PIN['GPIO'+n] if esp else n if n.startswith('A') else 'D'+n)
    add('U1','esp32_devkitc_v4' if esp else 'uno_r3_usb','USB powered',620,150)
    pots = [k for k in mapping if k.endswith('_POT')]
    for i,key in enumerate(pots,1):
        ref = f'RV{i}'
        add(ref,'potentiometer','10 kohm',190,145+(i-1)*195)
        rails[supply].append(ref+'.1')
        rails['GND'].append(ref+'.2')
        tap = []
        if cap:
            add('C1','capacitor','100 nF',190,355)
            rails['GND'].append('C1.2')
            tap.append('C1.1')
        join(key,pin(key),ref+'.W',*tap)
    if pots and esp:
        notes.append('Keep analog inputs on the 3.3 V rail only. Check attenuation and expect ADC saturation near the ends.')
    if 'TRIGGER_PIN' in mapping:
        add('S1','hc_sr04','',180 if esp else 1040,130)
        rails['GND'].append('S1.GND')
        join('TRIG',pin('TRIGGER_PIN'),'S1.TRIG')
        if esp:
            add('V1','dc_source','5 V',180,650)
            add('R4','resistor','2.2 kohm',180,300)
            add('R5','resistor','3.3 kohm',180,475)
            rails['GND'].extend(['V1.-','R5.2'])
            join('EXT5V','V1.+','S1.VCC')
            join('ECHO5','S1.ECHO','R4.1')
            join('ECHO3','R4.2','R5.1',pin('ECHO_PIN'))
            notes.append('Separate regulated 5 V for sonar only. Use 1% divider resistors for nominal 3.0 V Echo. Confirm 3.3 V TRIG compatibility. Never connect 5 V Echo directly to GPIO.')
        else:
            rails[supply].append('S1.VCC')
            join('ECHO',pin('ECHO_PIN'),'S1.ECHO')
    for key in ('BUTTON_PIN','PULSE_PIN','TANK_SWITCH'):
        if key in mapping:
            add('SW1','switch' if key=='TANK_SWITCH' else 'pushbutton','',
                190 if esp and key!='TANK_SWITCH' else 1040,405 if esp else 125)
            rails['GND'].append('SW1.2')
            join(key,pin(key),'SW1.1')
            notes.append('The firmware uses INPUT_PULLUP. A closed contact reads LOW.')
    leds = [k for k in mapping if k.endswith('_LED')]
    for i,key in enumerate(leds,1):
        y = 145+175*((len(leds)-i) if esp else i-1+int('SW1.2' in rails['GND'] or 'TRIGGER_PIN' in mapping))
        r,d = 'R'+str(i),'D'+str(i)
        add(r,'resistor','470 ohm',1040,y)
        add(d,'led',key.split('_')[0].title(),1390,y)
        rails['GND'].append(d+'.K')
        join(key,pin(key),r+'.1')
        join(d+'_A',r+'.2',d+'.A')
    for net,pins in rails.items():
        if len(pins)>1:
            nets.append(dict(name=net,pins=pins,label_only=True))
    design = Design(title=name.replace('-',' ').title()+' · '+board+' demo',components=parts,nets=nets,notes=notes)
    errors = check_design(design)['errors']
    if errors:
        raise ValueError(errors[0]['message'])
    return design

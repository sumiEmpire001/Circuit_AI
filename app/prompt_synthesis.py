"""Trainable selection of low-voltage circuits with checked pin-level recipes."""
from collections import Counter
from functools import lru_cache
import json
import math
from pathlib import Path
import re

from app.constraint_parser import LIST_SEPARATOR, VALUE, parse_component, parse_constraints
from app.design import Design, voltage

FILTER_PORTS = {'V1':'dc_source', 'J1':'connector2', 'J2':'connector3'}
FILTER_GND = 'V1.- J1.2 J2.2'
BUTTON_PARTS = {'V1':'dc_source','U1':'arduino_uno','R1':'resistor','SW1':'pushbutton','J1':'connector2'}
BUTTON_GND = 'V1.- U1.GND J1.2'
RECIPES = {
    'rc_low': ({**FILTER_PORTS,'R1':'resistor','C1':'capacitor'},
               {'INPUT':'V1.+ J1.1 R1.1','OUTPUT':'R1.2 C1.1 J2.1','RETURN':FILTER_GND+' C1.2'}),
    'rc_high': ({**FILTER_PORTS,'R1':'resistor','C1':'capacitor'},
                {'INPUT':'V1.+ J1.1 C1.1','OUTPUT':'C1.2 R1.1 J2.1','RETURN':FILTER_GND+' R1.2'}),
    'rl_low': ({**FILTER_PORTS,'R1':'resistor','L1':'inductor'},
               {'INPUT':'V1.+ J1.1 L1.1','OUTPUT':'L1.2 R1.1 J2.1','RETURN':FILTER_GND+' R1.2'}),
    'rl_high': ({**FILTER_PORTS,'R1':'resistor','L1':'inductor'},
                {'INPUT':'V1.+ J1.1 R1.1','OUTPUT':'R1.2 L1.1 J2.1','RETURN':FILTER_GND+' L1.2'}),
    'rlc_low': ({'V1':'dc_source','R1':'resistor','L1':'inductor','C1':'capacitor','J1':'connector2'},
                {'INPUT':'V1.+ R1.1','SERIES':'R1.2 L1.1','OUTPUT':'L1.2 C1.1 J1.1',
                 'RETURN':'V1.- C1.2 J1.2'}),
    'button_low': (BUTTON_PARTS,
                   {'SUPPLY':'V1.+ U1.5V R1.1','BUTTON':'U1.D2 R1.2 SW1.1 J1.1',
                    'RETURN':BUTTON_GND+' SW1.2'}),
    'button_high': (BUTTON_PARTS,
                    {'SUPPLY':'V1.+ U1.5V SW1.1','BUTTON':'U1.D2 R1.1 SW1.2 J1.1',
                     'RETURN':BUTTON_GND+' R1.2'}),
    'pot_read': ({'V1':'dc_source','U1':'arduino_uno','RV1':'potentiometer','C1':'capacitor','J1':'connector2'},
                 {'SUPPLY':'V1.+ U1.5V RV1.1','ANALOG':'RV1.W U1.A0 C1.1 J1.1',
                  'RETURN':'V1.- U1.GND RV1.2 C1.2 J1.2'}),
    'fused_led': ({'V1':'dc_source','F1':'fuse','SW1':'switch','R1':'resistor','D1':'led'},
                  {'SUPPLY':'V1.+ F1.1','FUSED':'F1.2 SW1.1','SWITCHED':'SW1.2 R1.1',
                   'ANODE':'R1.2 D1.A','RETURN':'V1.- D1.K'}),
    'fused_motor': ({'V1':'dc_source','F1':'fuse','SW1':'switch','M1':'dc_motor','D1':'diode'},
                    {'SUPPLY':'V1.+ F1.1','FUSED':'F1.2 SW1.1','SWITCHED':'SW1.2 M1.+ D1.K',
                     'RETURN':'V1.- M1.- D1.A'}),
}
TITLES = {
    'rc_low':'RC low-pass filter','rc_high':'RC high-pass filter','rl_low':'RL low-pass filter',
    'rl_high':'RL high-pass filter','rlc_low':'Damped RLC low-pass filter',
    'button_low':'Arduino Uno active-low D2 button','button_high':'Arduino Uno active-high D2 button',
    'pot_read':'Arduino Uno filtered potentiometer on A0','fused_led':'Fused switched LED indicator',
    'fused_motor':'Fused manual DC motor with flyback protection',
}
# The trained score selects the candidate. These constraints reject unsupported or contradictory goals.
GOAL = {
    'rc_low': (r'\brc\b',r'low pass|pass(?:es)? low|keeps? low|attenuates? high|smooth|suppresses? high'),
    'rc_high': (r'\brc\b',r'high pass|pass(?:es)? high|keeps? high|rejects? low|blocks? dc|removes? dc'),
    'rl_low': (r'\brl\b',r'low pass|pass(?:es)? low|keeps? low|attenuates? high|smooth|suppresses? high'),
    'rl_high': (r'\brl\b',r'high pass|pass(?:es)? high|keeps? high|rejects? low|blocks? dc|removes? dc'),
    'rlc_low': (r'\brlc\b',r'low pass|pass(?:es)? low|keeps? low|attenuates? high|smooth|suppresses? high'),
    'button_low': (r'\bd2\b',r'button|pushbutton',r'active low|pull up|pressed low|low when (?:the button is )?pressed'),
    'button_high': (r'\bd2\b',r'button|pushbutton',r'active high|pull down|pressed high|high when (?:the button is )?pressed'),
    'pot_read': (r'\ba0\b',r'potentiometer|pot\b|wiper',r'filter|smooth'),
    'fused_led': (r'\bled\b',r'switch',r'fus'),
    'fused_motor': (r'\bmotor\b',r'switch',r'fus',r'flyback|freewheel'),
}
GOAL_WORDS = frozenset('''
a ac active an analog and arduino at attenuation bench breakout button capacitor circuit dc coupled create bypass supply cutoff d2 board diode
diagram draw draft filtered filter filters for that frequencies from fuse fused go goes hard high input keep keeps lab led light
low lower make manual motor frequencies is normally open of on output pass passive passes port pot potentiometer power press
pressed project protection pull pushbutton rc read rejects removes resistor rl rlc schematic series shunt signal smooth
smoothed smoothing suppress suppresses switch switches switched switching symmetrical test the this to two type uno up
using voltage when highpass lowpass with wiper frequency freewheel flyback damped damp resistor indicator analog pin a0
filtering through it off driven simple measurement blocking blocks down sense let toggled drive return fast slow changes
component stage show build have want i would like please network schematic demonstration wiring
carry bench reference limited by powered one use attenuates frequency module isolated
'''.split())
ROLE_PREFIX = dict(dc_source='V',resistor='R',capacitor='C',inductor='L',potentiometer='RV',
                   connector2='J',connector3='J',arduino_uno='U',pushbutton='SW',switch='SW',fuse='F',
                   led='D',dc_motor='M',diode='D')
INVENTORY = re.compile(r'(?:^|[\n;])\s*(?:parts|components|bom)\s*:\s*', re.I)
GOAL_HEADER = re.compile(r'(?:^|[\n;])\s*(?:goal|function|purpose)\s*:\s*', re.I)
WIRING = re.compile(r'(?:^|[\n;])\s*(?:wiring|connections)\s*:\s*',re.I)
NUMBERLESS = re.compile(r'\b(?:mains|house wiring|home wiring|consumer unit|distribution board|breaker panel|utility service|three[- ]phase)\b',re.I)


def goal_tokens(text):
    return re.findall(r'[a-z0-9]+', text.casefold())


def model_tokens(text):
    text = ' '.join(goal_tokens(text))
    text = re.sub(r'(?:attenuates?|suppresses?) high(?: frequencies)?', 'low pass', text)
    text = re.sub(r'rejects? low(?: frequencies)?|blocks? dc|removes? dc', 'high pass', text)
    text = re.sub(r'(low|high) when (?:the button is )?pressed', r'active \1', text)
    return text.split()


@lru_cache(maxsize=1)
def weights():
    return json.loads(Path(__file__).with_name('prompt_synthesis_weights.json').read_text())


def rank_goals(goal):
    model = weights()
    vocab = set(model['vocabulary'])
    words = [token for token in model_tokens(goal) if token in vocab]
    scores = {}
    for label, counts in model['counts'].items():
        denominator = model['totals'][label]+.1*len(vocab)
        scores[label] = sum(math.log((counts.get(word,0)+.1)/denominator) for word in words)
    return sorted(scores,key=scores.get,reverse=True)


def prompt_sections(prompt):
    header = GOAL_HEADER.search(prompt)
    parts = INVENTORY.search(prompt)
    if not parts:
        matches = list(re.finditer(r'\b(?:using|with|i (?:only )?have|my parts are)\s+(?:these parts\s*:\s*)?',prompt,re.I))
        parts = matches[-1] if matches else None
    if not parts:
        return None
    wiring = WIRING.search(prompt,parts.end())
    end = wiring.start() if wiring else len(prompt)
    if header and header.start()>parts.start():
        goal = prompt[header.end():end].strip(' .;,\n')
        inventory = prompt[parts.end():header.start()]
    else:
        goal = prompt[header.end() if header else 0:parts.start()].strip(' .;,\n')
        inventory = prompt[parts.end():end]
    return goal,inventory,prompt[wiring.end():] if wiring else None


def read_inventory(text):
    descriptions = [p.strip(' \t.*•-') for p in re.split(r'[\n;]+',text)
                    if p.strip(' \t.*•-')]
    parts = []
    refs = set()
    for description in descriptions:
        for entry in LIST_SEPARATOR.split(description):
            entry = re.sub(r'^(?:an?|one)\s+', '',entry.strip(),flags=re.I)
            prefix = re.fullmatch(r'([A-Za-z][A-Za-z0-9_+-]{0,31})\s*[:=]\s*(.+)',entry)
            if prefix:
                entry = f'{prefix[2]} named {prefix[1]}'
            explicit = re.search(r'\s(?:named|as)\s+\S+$',entry,re.I)
            component = parse_component(entry if explicit else f'{entry} named Part')
            if explicit:
                if component['ref'] in refs:
                    raise ValueError(f'Duplicate component {component["ref"]}.')
                refs.add(component['ref'])
            else:
                component['ref'] = None
            parts.append(component)
    for part in parts:
        if part['ref'] is None:
            prefix = ROLE_PREFIX.get(part['part'],'X')
            index = 1
            while (ref := prefix+str(index)) in refs:
                index += 1
            part['ref'] = ref
            refs.add(ref)
    return parts


def validate_low_voltage(label, components):
    by_part = {c['part']:c for c in components}
    supply = voltage(by_part['dc_source']['value'])
    if supply is None or not 0 < supply <= 12:
        raise ValueError('Provide an isolated DC supply of at most 12 V for this draft topology.')
    if label in {'button_low','button_high','pot_read'} and supply != 5:
        raise ValueError('This Arduino Uno circuit requires a regulated 5 V supply.')
    if label=='fused_led':
        value = VALUE.fullmatch(by_part['resistor']['value'])
        scale = {'ohm':1,'kohm':1000,'Mohm':1_000_000}
        if not value or value[2] not in scale or float(value[1])*scale[value[2]] < supply/.02:
            raise ValueError('Specify a series resistor that limits the LED current to 20 mA or less even at zero forward voltage.')


def recipe_variant(label, bypass=False):
    required,nets = RECIPES[label]
    if bypass and label in {'button_low','button_high'}:
        return ({**required,'C1':'capacitor'},
                {**nets,'SUPPLY':nets['SUPPLY']+' C1.1','RETURN':nets['RETURN']+' C1.2'})
    return required,nets


def recipe_design(label, components):
    required, nets = recipe_variant(label,any(c['part']=='capacitor' for c in components))
    actual = {c['part']:c['ref'] for c in components}
    validate_low_voltage(label,components)
    def convert(terminal):
        ref,pin = terminal.split('.')
        return f'{actual[required[ref]]}.{pin}'
    notes = []
    if label in {'rc_low','rc_high','rl_low','rl_high'}:
        notes.append('The two-pin header exposes input and return. The three-pin header carries output on pin 1 and return on pin 2. Pin 3 is open. Disconnect the bench source before attaching another source.')
    if label in {'button_low','button_high','pot_read'}:
        notes.append('Use a regulated 5 V supply on the stated 5 V rail. Remove other power sources before using that rail as an input. Firmware is required.')
    if label.startswith('fused'):
        notes.append('Verify fuse, switch and load ratings against the actual supply and load. The circuit is an isolated low-voltage draft.')
    if label=='fused_motor':
        notes.append('The flyback diode is reverse-biased during normal operation. Verify its reverse voltage and forward current against motor and supply ratings.')
    return Design(title=TITLES[label],components=components,
                  nets=[dict(name=name,pins=[convert(p) for p in pins.split()]) for name,pins in nets.items()],
                  notes=notes)


def clarify_inventory(components):
    counts = Counter(c['part'] for c in components)
    possible = [TITLES[label] for label in RECIPES
                if any(Counter(recipe_variant(label,bypass)[0].values())==counts for bypass in (False,True))]
    if possible:
        return ValueError(f'This parts list could be used for: {" or ".join(possible)}. Say what it should do or specify exact pin connections.')
    return ValueError('The parts list can describe more than one circuit. Add what it should do or specify which pins connect.')


def parse_inventory_prompt(prompt):
    if NUMBERLESS.search(prompt):
        # Only intercept ambiguous functional house/mains requests. Existing exact pin-level
        # descriptions keep their validation path and do not use automatic inference.
        if not re.search(r'\b(?:connect|join|tie|wire)\s+\w+\.',prompt,re.I):
            raise ValueError('House or mains wiring needs a jurisdiction, supply configuration, equipment ratings and a reviewed wiring plan. Specify these details or request an isolated low-voltage control circuit.')
    sections = prompt_sections(prompt)
    if sections is None:
        if len(re.split(r'[,;\n]+',prompt))>=5:
            try:
                components = read_inventory(prompt)
            except ValueError:
                return None
            if len(components)>=5:
                raise clarify_inventory(components)
        return None
    goal,text,wiring = sections
    if wiring is None and not re.search(r'\b(?:parts|components|bom)\s*:',prompt,re.I):
        # Let the established parsers handle their natural part descriptions.
        if not re.search(r'[,\n;]',text) or len(re.split(r'[,;\n]+',text)) < 5:
            return None
    try:
        components = read_inventory(text)
    except ValueError:
        if not re.search(r'\b(?:parts|components|bom)\s*:',prompt,re.I) and wiring is None:
            return None
        raise
    if wiring is not None:
        declarations = [f"Use {c['value']} {c['part']} named {c['ref']}." for c in components]
        return parse_constraints('\n'.join([*declarations,wiring]))
    actual = Counter(c['part'] for c in components)
    words = goal_tokens(goal)
    goal_text = ' '.join(words)
    allowed = all(word in GOAL_WORDS for word in words)
    bypass = bool(re.search(r'\bsupply bypass capacitor\b',goal_text))
    compatible = {label for label in RECIPES
                  if Counter(recipe_variant(label,bypass)[0].values())==actual}
    matches = [label for label in compatible if all(re.search(rule,goal_text) for rule in GOAL[label])]
    if bypass:
        matches = [label for label in matches if label in {'button_low','button_high'}]
    # A unique electrical interpretation is required independently of the learned preference.
    if not allowed or len(matches)!=1:
        if not goal:
            raise clarify_inventory(components)
        raise ValueError('This goal and parts list need a clearer wiring description. Specify the desired function or exact pin connections.')
    prediction = next((label for label in rank_goals(goal) if label in compatible),None)
    if prediction != matches[0]:
        raise ValueError('The model and circuit constraints disagree on the requested topology. State the exact pin connections.')
    return recipe_design(prediction,components)

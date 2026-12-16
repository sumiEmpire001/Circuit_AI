"""Translate complete, pin-explicit prose into the existing Design model."""
from collections import defaultdict
from itertools import count
from math import isfinite
import re

from app.catalog import CATALOG
from app.design import Design
from app.symbol_library import lookup, specification

IDENTIFIER = r'[A-Za-z_][A-Za-z0-9_+\-]{0,31}'
DECLARATION = re.compile(
    rf'(?:an?\s+)?(?P<part_value>.+?)\s+(?:named|as)\s+(?P<ref>{IDENTIFIER})', re.I
)
REFERENCE_DECLARATION = re.compile(rf'({IDENTIFIER})\s+is\s+(.+)', re.I)
CONNECTION = re.compile(rf'(?:connect|join|tie|wire)\s+(.+?)(?:\s+together)?(?:\s+(?:on|as)\s+net\s+({IDENTIFIER}))?', re.I)
NET_FIRST = re.compile(
    rf'(?:(?:on|for) net ({IDENTIFIER}),\s*(?:connect|join|tie|wire)|net ({IDENTIFIER})\s+joins?)\s+(.+)', re.I)
OPEN_TERMINALS = re.compile(r'leave\s+(.+?)\s+(?:open|unconnected)', re.I)
TERMINAL = re.compile(
    rf'({IDENTIFIER})(?:\s+(?:pin|terminal)\s+|\s+|\.)'
    r'(/?[A-Za-z0-9_+\-−\u0305]+(?:[.\/ \t]+[A-Za-z0-9_+\-−\u0305]+){0,3})'
    r'(?:\s*\(([^()]{1,48})\))?', re.I
)
LIST_SEPARATOR = re.compile(r'\s*,\s*(?:and\s+)?|\s+(?:and|to|together with)\s+', re.I)
NUMBER = r'(?:\d+(?:\.\d+)?|\.\d+)'

PART_NAMES = {
    'dc source': 'dc_source', 'resistor': 'resistor', 'capacitor': 'capacitor',
    'polarized capacitor': 'capacitor_polarized', 'inductor': 'inductor',
    'potentiometer': 'potentiometer', 'connector': 'connector2',
    **{f'{count}{separator}pin {name}': f'connector{pins}'
       for word, pins in (('two', 2), ('three', 3), ('four', 4))
       for count in (word, str(pins)) for separator in ('-', ' ') for name in ('connector', 'header')},
    'dc motor': 'dc_motor', 'brushed dc motor': 'dc_motor',
    'momentary pushbutton': 'pushbutton', 'normally open switch': 'switch',
    'led': 'led', 'ne555p': 'ne555p', 'lm324n': 'lm324n',
    'n-channel mosfet': 'nmos', 'p-channel mosfet': 'pmos',
    'npn transistor': 'npn', 'pnp transistor': 'pnp',
    'arduino uno': 'arduino_uno', 'arduino uno r3': 'arduino_uno', 'arduino mega 2560 rev3': 'arduino_mega', 'photoresistor': 'ldr',
    'esp32 devkitc v4': 'esp32_devkitc_v4',
    'dc power supply': 'dc_source', 'dc supply': 'dc_source',
    'electrolytic capacitor': 'capacitor_polarized',
    'light dependent resistor': 'ldr', 'light-dependent resistor': 'ldr',
    'hc-sr04': 'hc_sr04', 'hc-sr04 ultrasonic sensor': 'hc_sr04',
    'hc-sr501': 'hc_sr501', 'hc-sr501 pir sensor': 'hc_sr501',
    'classic arduino nano': 'arduino_nano_classic', 'arduino nano classic':'arduino_nano_classic',
    'ks0061':'ks0061', 'ks0349 active buzzer':'ks0349_buzzer',
    'ks0048':'water_level_analog', 'analog water level sensor':'water_level_analog',
    **{spec['name'].lower():part for part,spec in CATALOG.items() if part.startswith('ks0349_')},
    'sparkfun sen-13676': 'sparkfun_bme280_sen13676',
    'sparkfun bme280 sen-13676': 'sparkfun_bme280_sen13676',
    'bare dht22': 'dht22_bare', 'dht22 bare sensor': 'dht22_bare',
    'sg90': 'sg90_external', 'sg90 servo': 'sg90_external',
    '5 v i2c lcd1602': 'lcd1602_i2c_5v', 'i2c 1602 lcd 5 v': 'lcd1602_i2c_5v',
}
PIN_ALIASES = {
    'dc_source': {'POSITIVE': '+', 'NEGATIVE': '-'},
    'capacitor_polarized': {'POSITIVE': '+', 'NEGATIVE': '-'},
    'diode': {'ANODE': 'A', 'CATHODE': 'K'},
    'led': {'ANODE': 'A', 'CATHODE': 'K'},
    'lm311p': {'EMITTER': '1', 'COLLECTOR': '7', 'BALANCE': '5'},
}
for transistor in ('nmos', 'pmos'):
    PIN_ALIASES[transistor] = {'GATE': 'G', 'DRAIN': 'D', 'SOURCE': 'S'}
for transistor in ('npn', 'pnp'):
    PIN_ALIASES[transistor] = {'BASE': 'B', 'COLLECTOR': 'C', 'EMITTER': 'E'}
UNIT_FAMILIES = {
    'dc_source': {'v': 'V', 'volt': 'V', 'volts': 'V'},
    'resistor': {'ohm': 'ohm', 'kohm': 'kohm', 'Mohm': 'Mohm', 'mohm': 'mohm',
                 'ohms':'ohm', 'kiloohm':'kohm', 'kiloohms':'kohm'},
    'capacitor': {'pf': 'pF', 'nf': 'nF', 'uf': 'uF', 'mf': 'mF', 'f': 'F'},
    'inductor': {'nh': 'nH', 'uh': 'uH', 'mh': 'mH', 'h': 'H', 'millihenry':'mH', 'millihenries':'mH'},
    'fuse': {'ma': 'mA', 'a': 'A', 'milliamp':'mA', 'milliamps':'mA', 'amp':'A', 'amps':'A'},
}
for prefix, symbol in (('pico','pF'), ('nano','nF'), ('micro','uF'), ('milli','mF'), ('','F')):
    for suffix in ('farad','farads'):
        UNIT_FAMILIES['capacitor'][prefix+suffix] = symbol
UNIT_FAMILIES['potentiometer'] = UNIT_FAMILIES['resistor']
UNIT_FAMILIES['capacitor_polarized'] = UNIT_FAMILIES['capacitor']
VALUE = re.compile(rf'({NUMBER})\s*([a-zA-ZµμΩ]+)')
NAMES = {
    **{part: part for part in CATALOG},
    **{spec['mpn'].lower(): part for part, spec in CATALOG.items() if spec.get('mpn')},
    **PART_NAMES,
}
ORDERED_NAMES = sorted(NAMES, key=len, reverse=True)
DASHES = str.maketrans({'‐':'-','‑':'-','–':'-','−':'-'})
PART_HINTS = {
    'esp32': 'Give the exact board name, such as ESP32 DevKitC V4.',
    'lcd': 'Give the display model and say whether it uses parallel pins or an I2C backpack.',
    'i2c lcd': 'Give the display size and backpack voltage, such as 5 V I2C LCD1602.',
    'dht22': 'Specify the bare four-pin sensor or give the module model and pin labels.',
    'relay': 'Give the relay or module model, supply voltage and input rating.',
    'battery': 'Give the battery voltage and type, or the exact battery model.',
}
VALUE_EXAMPLES = {
    'resistor':'330 ohm', 'potentiometer':'10 kohm', 'capacitor':'100 nF',
    'capacitor_polarized':'10 uF', 'dc_source':'5 V', 'inductor':'1 mH', 'fuse':'100 mA',
}


def matches_constraint_prompt(prompt):
    return bool(re.match(
        rf'^\s*(?:title\s*:|(?:use|install|mount|fit)\s+.+?\b(?:named|as)\s+|create a circuit\.|{IDENTIFIER}\s+is\s+)',
        prompt, re.I,
    ))


def parse_component(description, *, allow_unnamed=False):
    match = DECLARATION.fullmatch(description)
    if match:
        declaration = match['part_value']
        ref = match['ref'].upper()
    elif allow_unnamed:
        declaration, ref = re.sub(r'^an?\s+', '',description,flags=re.I), None
    else:
        raise ValueError(f'Could not read the component entry “{description}”. Use a part name and reference, such as “330 ohm resistor named R1”.')
    declaration = ' '.join(declaration.split()).translate(DASHES)
    entry = f'“{declaration}”'+(f' ({ref})' if ref else '')
    package = re.fullmatch(r'(.+?)\s*\(([A-Z0-9-]+)\)', declaration, re.I)
    if package and package[1].lower() in NAMES:
        model = NAMES[package[1].lower()]
        expected = CATALOG[model].get('package', '').split(' (', 1)[0]
        if package[2].casefold() != expected.casefold():
            raise ValueError(f'Package {package[2]} does not match the catalog entry for {package[1]}.')
        declaration = package[1]
    lowered = declaration.casefold()
    part = NAMES.get(lowered)
    value = ''
    if part is None:
        try:
            part = lookup(declaration)
        except ValueError as exc:
            raise ValueError(f'Component {entry} is ambiguous. {exc}') from exc
    if part is None:
        for name in ORDERED_NAMES:
            if lowered.endswith(' '+name):
                part, value = NAMES[name], declaration[:-len(name)].strip()
                break
            if NAMES[name] in UNIT_FAMILIES and lowered.startswith(name+' '):
                part, value = NAMES[name], declaration[len(name):].strip()
                break
    if part is None:
        hint = PART_HINTS.get(lowered,'Use the exact part number or search the Studio component library.')
        raise ValueError(f'Unrecognized component {entry}. {hint}')
    family = UNIT_FAMILIES.get(part)
    if family:
        value = value.replace('µ','u').replace('μ','u').replace('Ω','ohm').replace('ω','ohm')
        if part in {'resistor','potentiometer'}:
            shorthand = re.fullmatch(rf'({NUMBER})\s*([kKMRr])',value)
            if shorthand:
                suffix = {'k':'kohm','K':'kohm','M':'Mohm','R':'ohm','r':'ohm'}[shorthand[2]]
                value = f'{shorthand[1]} {suffix}'
        parsed = VALUE.fullmatch(value)
        unit = None
        if parsed:
            spelling = parsed[2]
            if spelling.startswith('M') and spelling.casefold() in {'mohm','mf','mh','ma'}:
                unit = family.get(spelling)
            else:
                unit = family.get(spelling.lower())
        if not unit or not isfinite(float(parsed[1])) or not float(parsed[1])>0:
            raise ValueError(f'Provide a positive value in a supported unit for {entry}, such as {VALUE_EXAMPLES[part]}.')
        number = '0' + parsed[1] if parsed[1].startswith('.') else parsed[1]
        value = f'{number} {unit}'
    elif part=='led' and value.lower() in {'red','green','blue','amber','yellow','white'}:
        value = value.capitalize()
    elif value:
        raise ValueError(f'Unrecognized value or constraint “{value}” for component {entry}.')
    return dict(ref=ref, part=part, value=value)


def pin_label_spellings(part, label):
    label = ' '.join(label.upper().split())
    if part == 'esp32_devkitc_v4' and label:
        # Board labels include the physical header position followed by its aliases.
        signal = label.split(maxsplit=1)[1]
        if re.fullmatch(r'GPIO\d+', signal):
            return {label, signal, signal[2:]}
        return {label, *(name.strip() for name in signal.split('/'))}
    return {label} if label else set()


def datasheet_spelling(label):
    label = label.upper().replace('−', '-')
    return re.sub(r'[ \t/]+', '_', re.sub(r'Q\u0305$', 'Q_N', label))


def resolve_terminal(token, components):
    match = TERMINAL.fullmatch(token)
    if not match:
        raise ValueError(f'Use a pin number or label for “{token}”.')
    ref, pin = match[1].upper(), match[2].upper().replace('−', '-')
    component = components.get(ref)
    if component is None:
        raise ValueError(f'Unknown component {ref}.')
    part = component['part']
    spec = CATALOG.get(part) or specification(part)
    aliases = PIN_ALIASES.get(part, {})
    labels = spec.get('pin_labels', {})
    def matches_label(label, number):
        active_low = label.startswith('/')
        if active_low and number not in spec.get('active_low', ()):
            return False
        spelling = datasheet_spelling(label.removeprefix('/'))
        return (aliases.get(spelling) == number or spelling in {
            datasheet_spelling(name) for name in pin_label_spellings(part, labels.get(number, ''))
        })

    if part == 'esp32_devkitc_v4':
        pin = pin.replace('.', '_')
    pin = next((name for name,number in spec.get('header_numbers',{}).items() if number==pin),pin)
    annotation = match[3]
    if annotation:
        if pin not in spec['pins'] or not matches_label(annotation.strip(), pin):
            raise ValueError(f'Pin label “{annotation}” does not match physical terminal {ref}.{pin}.')
        return f'{ref}.{pin}'
    pin = aliases.get(pin, pin)
    if pin not in spec['pins']:
        candidates = [number for number in labels if matches_label(pin, number)]
        if len(candidates)>1:
            raise ValueError(f'Ambiguous pin label {ref}.{pin}. Use the physical pin number.')
        if candidates:
            pin = candidates[0]
    if pin not in spec['pins']:
        raise ValueError(f'Unknown pin {ref}.{pin}.')
    return f'{ref}.{pin}'


def parse_constraints(prompt):
    """Consume every clause and validate the explicit assignments as a single graph."""
    title = 'Circuit from pin-level prompt'
    title_seen = False
    components = {}
    claims = []
    opens = []
    clauses = re.split(r'[;\n]+|(?<=\.)[ \t]+', prompt.strip())
    for raw_clause in clauses:
        clause = raw_clause.strip().removesuffix('.').strip()
        if not clause or clause.lower() == 'create a circuit':
            continue
        subject, _, description = clause.partition(' ')
        assignment = REFERENCE_DECLARATION.fullmatch(clause)
        if subject.lower() in {'use','install','mount','fit'} or assignment:
            declarations = [f'{assignment[2]} named {assignment[1]}'] if assignment else LIST_SEPARATOR.split(description)
            for declaration in declarations:
                component = parse_component(declaration)
                ref = component['ref']
                if ref in components:
                    raise ValueError(f'Duplicate component {ref}.')
                components[ref] = component
        elif clause.lower().startswith('title:'):
            if title_seen or not clause[6:].strip():
                raise ValueError('Provide at most one nonempty title.')
            title = clause[6:].strip()
            title_seen = True
        elif claim := CONNECTION.fullmatch(clause):
            claims.append((claim[2].upper() if claim[2] else None, LIST_SEPARATOR.split(claim[1])))
        elif claim := NET_FIRST.fullmatch(clause):
            claims.append(((claim[1] or claim[2]).upper(), LIST_SEPARATOR.split(claim[3])))
        elif declaration := OPEN_TERMINALS.fullmatch(clause):
            opens.extend(LIST_SEPARATOR.split(declaration[1]))
        else:
            raise ValueError(f'Unsupported clause “{clause[:100]}”. Use explicit pin connections.')

    nets = connected_nets(claims, components)
    used = {pin for net in nets for pin in net['pins']}
    for token in opens:
        terminal = resolve_terminal(token, components)
        if terminal in used:
            raise ValueError(f'{terminal} is both wired and declared open.')
        ref, pin = terminal.split('.')
        part = components[ref]['part']
        spec = CATALOG.get(part) or specification(part)
        if pin in spec['required']:
            raise ValueError(f'{terminal} is required for the selected part. Specify its connection.')
    return Design(title=title, components=list(components.values()), nets=nets)


def connected_nets(claims, components):
    """Join stated terminal groups and reject merges of differently named nets."""
    adjacency = defaultdict(set)
    names = defaultdict(set)
    anchors = {}
    for name, terminals in claims:
        pins = [resolve_terminal(token, components) for token in terminals]
        if len(set(pins)) < 2 or len(set(pins))!=len(pins):
            raise ValueError('A connection needs at least two distinct terminals without repetitions.')
        first = pins[0]
        if name:
            first = anchors.setdefault(name, first)
            names[first].add(name)
        for pin in pins:
            adjacency[first].add(pin)
            adjacency[pin].add(first)

    if not adjacency:
        raise ValueError('Provide at least one connection with two or more terminals.')
    pin_order = {pin:index for index,pin in enumerate(adjacency)}
    generated = (f'N{i}' for i in count(1) if f'N{i}' not in anchors)
    seen = set()
    nets = []
    for start in adjacency:
        if start in seen:
            continue
        group = {start}
        pending = [start]
        while pending:
            for peer in adjacency[pending.pop()] - group:
                group.add(peer)
                pending.append(peer)
        seen.update(group)
        labels = {name for pin in group for name in names.get(pin, ())}
        if len(labels)>1:
            raise ValueError(f'Conflicting named nets: {", ".join(sorted(labels))}.')
        name = next(iter(labels)) if labels else next(generated)
        nets.append(dict(name=name, pins=sorted(group,key=pin_order.__getitem__)))
    return nets

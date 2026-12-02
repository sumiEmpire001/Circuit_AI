"""Score circuit intent locally and bind fully specified supported blocks to catalog pins."""
from functools import lru_cache
import json
from math import log
from pathlib import Path
import re

from app.catalog import CATALOG
from app.design import Design

CAP = r'(\d+(?:\.\d+)?)\s*(?:u|µ|μ)f'
VOLTS = r'(\d+(?:\.\d+)?)\s*v'
ASK = r'(?:draft|draw|wire|create|design|build|make|assemble)'
SENSOR = r'(lm35d[zt])(?:/nopb)?'
PACKAGE = r'(?:\s+(to-92|to-220))?'
LDO = r'(lm1117(?:dt|t|sx)-\d+\.\d+)(?:/nopb)?'
SENSOR_HEAD = re.compile(rf'{ASK}\s+an?\s+{SENSOR}{PACKAGE}\s+(?:as\s+)?(?:a\s+)?(?:basic\s+)?single[- ]supply\s+(?:analog\s+)?temperature sensor',re.I)
SENSOR_WIRING = re.compile(rf'(?:power|supply)\s+it\s+from\s+{VOLTS}\s+and\s+(?:bring out|expose|connect)\s+(?:the\s+)?analog\s+(?:output|voltage)\s+and\s+(?:ground|return)\s+to\s+a\s+two[- ]pin\s+(?:header|connector)',re.I)
LDO_HEAD = re.compile(rf'{ASK}\s+a\s+{VOLTS}\s+{LDO}\s+(?:linear|ldo)\s+regulator\s+from\s+a\s+{VOLTS}\s+(?:dc\s+)?supply',re.I)
LDO_CAPS = re.compile(rf'(?:put|place|use|fit)\s+a\s+{CAP}\s+(polarized|tantalum)\s+capacitor\s+on\s+both\s+the\s+input\s+and\s+output,?\s+(?:referenced|returned)\s+to\s+(?:common\s+)?ground',re.I)
LDO_PORT = re.compile(r'(?:expose|bring out)\s+the\s+regulated output and ground on a two[- ]pin\s+(?:connector|header)',re.I)

LATCH_HEAD = re.compile(
    rf'{ASK}\s+an?\s+active[- ]low\s+(?:s[- ]?r|set[- ]reset)\s+latch\s+'
    rf'(?:with|using)\s+two\s+(?:nand\s+)?gates\s+(?:of|from)\s+an?\s+sn74hc00n\s+and\s+a\s+{VOLTS}\s+(?:dc\s+)?supply',re.I)
LATCH_TERMINALS = re.compile(
    r'(?:keep|add|use|put)\s+a\s+(\d+(?:\.\d+)?)\s*(?:kohm|kΩ)\s+pull[- ]up\s+on\s+reset,?\s+'
    r'(?:expose|bring out)\s+set\s+and\s+reset\s+on\s+a\s+header,?\s+and\s+'
    r'(?:bring|take)\s+q\s+out\s+on\s+a\s+separate\s+connector',re.I)
LATCH_UNUSED = re.compile(r"(?:ground|tie to ground)\s+the\s+unused\s+gates['’]\s+inputs",re.I)
KOHM = r'(\d+(?:\.\d+)?)\s*(?:kohm|kΩ)'
NF = r'(\d+(?:\.\d+)?)\s*nf'
TWO_PIN_PORT = r'a\s+two[- ]pin\s+(?:header|connector)'
FILTERED_SENSOR_HEAD = re.compile(
    rf'{ASK}\s+an?\s+filtered\s+(?:analog\s+)?temperature sensor\s+(?:using|with)\s+(?:an?\s+)?'
    rf'{SENSOR}{PACKAGE}\s+powered\s+(?:from|by)\s+a\s+{VOLTS}\s+(?:dc\s+)?(?:supply|source)', re.I)
SENSOR_FILTER = re.compile(
    rf'(?:place|fit|use|add)\s+a\s+{KOHM}\s+series resistor\s+(?:at|on)\s+the sensor output\s+'
    rf'and\s+a\s+{NF}\s+shunt capacitor to ground\s+after it', re.I)
FILTERED_PORT = re.compile(
    rf'(?:expose|bring out)\s+the filtered output and (?:ground|return)\s+on\s+{TWO_PIN_PORT}', re.I)
SCHMITT_CLOCK_HEAD = re.compile(
    rf'{ASK}\s+an?\s+schmitt[- ]trigger\s+rc\s+(?:oscillator|clock)\s+(?:with|using)\s+'
    rf'one gate (?:from|of) an? sn74hc14n\s+powered\s+(?:by|from)\s+a\s+{VOLTS}\s+(?:dc\s+)?(?:source|supply)', re.I)
CLOCK_TIMING = re.compile(
    rf'(?:use|fit|add)\s+a\s+{KOHM}\s+feedback resistor\s+and\s+a\s+{NF}\s+timing capacitor to ground', re.I)
CLOCK_PORT = re.compile(
    rf'(?:bring|take)\s+the\s+(?:oscillator|clock) output and ground\s+to\s+{TWO_PIN_PORT}'
    r'\s+and\s+ground the unused inverter inputs', re.I)
SCHMITT_BUTTON_HEAD = re.compile(
    rf'{ASK}\s+an?\s+{VOLTS}\s+(?:dc\s+)?button inverter\s+(?:from|using)\s+one gate\s+'
    r'(?:of|from)\s+an?\s+sn74hc14n', re.I)
BUTTON_INPUT = re.compile(
    rf'(?:fit|use|add)\s+a\s+momentary pushbutton to ground\s+and\s+a\s+{KOHM}\s+'
    r'pull[- ]up on the gate input\s+so the output goes high when pressed', re.I)
BUTTON_PORT = re.compile(
    rf'(?:bring|take)\s+(?:the\s+)?output and ground\s+out\s+on\s+{TWO_PIN_PORT}', re.I)
INVERTER_UNUSED = re.compile(r'ground the (?:other|unused) inverter inputs', re.I)


@lru_cache(maxsize=1)
def weights():
    return json.loads(Path(__file__).with_name('block_intent_weights.json').read_text())


def classify_block(text):
    model=weights()
    vocab=set(model['vocabulary'])
    words=[word for word in re.findall(r'[a-z0-9]+',text.casefold()) if word in vocab]
    if not words:
        return 'other'
    scores=[]
    for label,counts in model['counts'].items():
        total=model['totals'][label]+0.5*len(vocab)
        scores.append((sum(log((counts.get(word,0)+0.5)/total) for word in words),label))
    return max(scores)[1]


def label_pin(part,physical_label):
    return next(pin for pin,label in CATALOG[part]['pin_labels'].items() if label==physical_label)


def dc_supply(volts,part):
    spec = CATALOG[part]
    lower, upper = spec['supply_range']
    upper = min(upper, 24)
    if not lower <= volts <= upper:
        model = spec.get('mpn', spec['name'])
        raise ValueError(f'Choose a single supply from {lower:g} to {upper:g} V for {model}.')
    return dict(ref='V1',part='dc_source',value=f'{volts:g} V')


def sensor_block(head,wiring):
    part=head[1].casefold()
    spec=CATALOG[part]
    if head[2] and not spec['package'].casefold().startswith(head[2].casefold()):
        raise ValueError(f'{spec["mpn"]} requires its catalog package {spec["package"]}.')
    components=[dc_supply(float(wiring[1]),part),dict(ref='U1',part=part),dict(ref='J1',part='connector2')]
    terms={'VCC':['V1.+','U1.'+label_pin(part,'VS')],
           'VOUT':['U1.'+label_pin(part,'VOUT'),'J1.1'],
           'RETURN':['V1.-','U1.'+label_pin(part,'GND'),'J1.2']}
    return Design(title=f'{spec["mpn"]} single-supply sensor',components=components,
                  nets=[dict(name=name,pins=pins) for name,pins in terms.items()],
                  notes=['J1 provides unloaded analog output and ground. Check output loading and cable requirements before adding hardware.'])


def ldo_block(head,caps):
    requested=float(head[1])
    mpn=head[2].upper()+'/NOPB'
    part=next((part for part,spec in CATALOG.items() if spec.get('mpn')==mpn and spec.get('regulator_output')),None)
    if not part or float(mpn.split('-')[1].split('/')[0])!=requested:
        raise ValueError('The regulator package and fixed output voltage must match a supported catalog part.')
    capacitance=float(caps[1])
    if not 10<=capacitance<=10000:
        raise ValueError('Specify output capacitance of at least 10 uF and check regulator ESR requirements.')
    components=[dc_supply(float(head[3]),part),dict(ref='U1',part=part),
                *[dict(ref=ref,part='capacitor_polarized',value=f'{capacitance:g} uF') for ref in ('C1','C2')],
                dict(ref='J1',part='connector2')]
    terms={'VIN':['V1.+','U1.'+label_pin(part,'VIN'),'C1.+'],
           'VOUT':['U1.'+label_pin(part,'VOUT'),'C2.+','J1.1'],
           'RETURN':['V1.-','U1.'+label_pin(part,'GND'),'C1.-','C2.-','J1.2']}
    return Design(title=f'{mpn} fixed regulator',components=components,
                  nets=[dict(name=name,pins=pins) for name,pins in terms.items()],
                  notes=['Confirm output capacitor type, ESR and thermal limits against the regulator datasheet.'])


def latch_block(head, terminals):
    part='sn74hc00n'
    resistance=float(terminals[1])
    if not 1<=resistance<=100:
        raise ValueError('Select a reset pull-up from 1 to 100 kohm for this latch draft.')
    def pin(label):
        return 'U1.'+label_pin(part,label)
    components=[dc_supply(float(head[1]),part),dict(ref='U1',part=part),
                dict(ref='R1',part='resistor',value=f'{resistance:g} kohm'),
                dict(ref='J1',part='connector3'),dict(ref='J2',part='connector2')]
    terms={
        'VCC':['V1.+','R1.1',pin('VCC')],
        'RETURN':['V1.-',pin('GND'),'J1.3','J2.2',*(pin(name) for name in ('3A','3B','4A','4B'))],
        'RESET_N':['J1.1','R1.2',pin('1A')],
        'SET_N':['J1.2',pin('2B')],
        'Q':[pin('2Y'),pin('1B'),'J2.1'],
        'Q_N':[pin('1Y'),pin('2A')],
    }
    return Design(title='SN74HC00N active-low SR latch',components=components,
                  nets=[dict(name=name,pins=pins) for name,pins in terms.items()],
                  notes=['Drive both active-low control inputs to defined logic levels. Avoid asserting both at once. Review supply bypassing for the physical build.'])


def filtered_sensor_block(head, filtering):
    part = head[1].casefold()
    spec = CATALOG[part]
    if head[2] and not spec['package'].casefold().startswith(head[2].casefold()):
        raise ValueError(f'{spec["mpn"]} requires its catalog package {spec["package"]}.')
    resistance, capacitance = map(float, filtering.groups())
    if not (1 <= resistance <= 100 and 1 <= capacitance <= 1000):
        raise ValueError('This unloaded LM35 filter supports 1–100 kohm in series and 1–1000 nF after the resistor.')
    components = [
        dc_supply(float(head[3]), part), dict(ref='U1', part=part),
        dict(ref='R1', part='resistor', value=f'{resistance:g} kohm'),
        dict(ref='C1', part='capacitor', value=f'{capacitance:g} nF'),
        dict(ref='J1', part='connector2'),
    ]
    terms = {
        'VCC': ['V1.+', 'U1.' + label_pin(part, 'VS')],
        'RETURN': ['V1.-', 'U1.' + label_pin(part, 'GND'), 'C1.2', 'J1.2'],
        'SENSOR': ['U1.' + label_pin(part, 'VOUT'), 'R1.1'],
        'FILTERED_OUT': ['R1.2', 'C1.1', 'J1.1'],
    }
    return Design(title=f'{spec["mpn"]} with isolated RC output', components=components,
                  nets=[dict(name=name, pins=pins) for name, pins in terms.items()],
                  notes=['Use a high-impedance receiver. Check loading and settling before connecting an ADC.',
                         'This single-supply configuration does not measure negative temperatures.'])


def schmitt_block(volts, resistance, capacitance=None):
    part = 'sn74hc14n'

    def pin(name):
        return 'U1.' + label_pin(part, name)

    components = [
        dc_supply(volts, part), dict(ref='U1', part=part),
        dict(ref='R1', part='resistor', value=f'{resistance:g} kohm'),
        dict(ref='J1', part='connector2'),
    ]
    terms = {
        'VCC': ['V1.+', pin('VCC')],
        'RETURN': ['V1.-', pin('GND'), *(pin(f'{i}A') for i in range(2, 7)), 'J1.2'],
    }
    if capacitance is None:
        if not 1 <= resistance <= 100:
            raise ValueError('Specify a pull-up from 1 to 100 kohm for this button circuit.')
        title = 'SN74HC14N active-high button output'
        components.append(dict(ref='S1', part='pushbutton'))
        terms['VCC'].append('R1.1')
        terms['RETURN'].append('S1.2')
        terms['BUTTON'] = [pin('1A'), 'R1.2', 'S1.1']
        terms['OUTPUT'] = [pin('1Y'), 'J1.1']
        notes = ['Mechanical switch bounce may cause multiple edges. Add debouncing if needed.']
    else:
        if not (10 <= resistance <= 1000 and 1 <= capacitance <= 1000):
            raise ValueError('This oscillator supports 10–1000 kohm and 1–1000 nF as timing components.')
        title = 'SN74HC14N Schmitt-trigger RC oscillator'
        components.append(dict(ref='C1', part='capacitor', value=f'{capacitance:g} nF'))
        terms['RETURN'].append('C1.2')
        terms['TIMING'] = [pin('1A'), 'R1.2', 'C1.1']
        terms['CLOCK'] = [pin('1Y'), 'R1.1', 'J1.1']
        notes = ['Frequency depends on Schmitt thresholds, supply voltage and component tolerances.']
    return Design(title=title, components=components,
                  nets=[dict(name=name, pins=pins) for name, pins in terms.items()],
                  notes=[*notes, 'Review supply bypassing and output loading for the physical build.'])


def parse_topology_block(prompt):
    clauses=re.split(r'[.!?]\s+',prompt.strip().rstrip('.!?'))
    if len(clauses) not in {2,3,4}:
        return None
    first=clauses[0]
    # Require an identifiable hardware anchor before applying the trained classifier.
    if not re.search(r'\b(?:lm(?:35d[zt]\b|1117)|sn74hc(?:00|14)n\b)', first, re.I):
        return None
    label=classify_block(prompt)
    if label=='temperature_sensor' and len(clauses)==2:
        head=SENSOR_HEAD.fullmatch(first)
        wiring=SENSOR_WIRING.fullmatch(clauses[1])
        if head and wiring:
            return sensor_block(head,wiring)
    if label=='fixed_ldo' and len(clauses)==3:
        head=LDO_HEAD.fullmatch(first)
        caps=LDO_CAPS.fullmatch(clauses[1])
        if head and caps and LDO_PORT.fullmatch(clauses[2]):
            return ldo_block(head,caps)
    if label=='nand_latch' and len(clauses)==3:
        head=LATCH_HEAD.fullmatch(first)
        terminals=LATCH_TERMINALS.fullmatch(clauses[1])
        if head and terminals and LATCH_UNUSED.fullmatch(clauses[2]):
            return latch_block(head,terminals)
    if label == 'filtered_temperature_sensor' and len(clauses) == 3:
        head = FILTERED_SENSOR_HEAD.fullmatch(first)
        filtering = SENSOR_FILTER.fullmatch(clauses[1])
        if head and filtering and FILTERED_PORT.fullmatch(clauses[2]):
            return filtered_sensor_block(head, filtering)
    if label == 'schmitt_rc_oscillator' and len(clauses) == 3:
        head = SCHMITT_CLOCK_HEAD.fullmatch(first)
        timing = CLOCK_TIMING.fullmatch(clauses[1])
        if head and timing and CLOCK_PORT.fullmatch(clauses[2]):
            return schmitt_block(float(head[1]), *map(float, timing.groups()))
    if label == 'schmitt_button' and len(clauses) == 4:
        head = SCHMITT_BUTTON_HEAD.fullmatch(first)
        input_clause = BUTTON_INPUT.fullmatch(clauses[1])
        if head and input_clause and BUTTON_PORT.fullmatch(clauses[2]) and INVERTER_UNUSED.fullmatch(clauses[3]):
            return schmitt_block(float(head[1]), float(input_clause[1]))
    return None

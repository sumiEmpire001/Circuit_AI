"""Score circuit intent locally and bind fully specified supported blocks to catalog pins."""
from functools import lru_cache
import json
from math import isfinite, log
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
THREE_PIN_INPUT = r'a\s+three[- ]pin\s+input\s+(?:header|connector)'
TWO_PIN_OUTPUT = r'a\s+two[- ]pin\s+output\s+(?:header|connector)'
GATE_MODELS = {'xor': 'sn74hc86n', 'and': 'sn74hc08n', 'or': 'sn74hc32n',
               'nand': 'sn74hc00n', 'nor': 'sn74hc02n'}
GATE_BREAKOUT_HEAD = re.compile(
    rf'{ASK}\s+an?\s+(xor|and|or|nand|nor)\s+gate breakout\s+(?:using|with)\s+one gate (?:of|from)\s+'
    rf'an?\s+(sn74hc(?:86|08|32|00|02)n)\s+and\s+a\s+{VOLTS}\s+(?:dc\s+)?(?:source|supply)', re.I)
GATE_BYPASS = re.compile(
    rf'(?:add|fit|place|use)\s+a\s+{NF}\s+(?:supply\s+)?(?:bypass|decoupling) capacitor across the supply', re.I)
GATE_PORTS = re.compile(
    rf'(?:bring|expose|route)\s+a,?\s+b\s+and ground\s+(?:to|on)\s+{THREE_PIN_INPUT}\s+'
    rf'and\s+y\s+and ground\s+(?:to\s+|on\s+)?{TWO_PIN_OUTPUT}', re.I)
GATE_UNUSED = re.compile(r'ground the (?:unused|other) gate inputs', re.I)
COMPARATOR_HEAD = re.compile(
    rf'{ASK}\s+a\s+window comparator breakout\s+(?:using|with)\s+both channels (?:of|from)\s+'
    rf'an?\s+(lm393p|lm2903p)\s+and\s+a\s+{VOLTS}\s+(?:dc\s+)?(?:supply|source)', re.I)
COMPARATOR_PULLUP = re.compile(
    rf'(?:put|add|fit|use)\s+a\s+{KOHM}\s+pull[- ]up(?: resistor)?\s+from the output to the supply', re.I)
COMPARATOR_PORTS = re.compile(
    r'(?:expose|bring|route)\s+the signal,?\s+lower reference,?\s+upper reference\s+and ground\s+(?:on|to)\s+'
    r'a\s+four[- ]pin\s+input\s+(?:header|connector)\s+'
    rf'and\s+the (?:result|output)\s+and ground\s+(?:on\s+|to\s+)?{TWO_PIN_OUTPUT}', re.I)
COMPARATOR_WINDOW = re.compile(
    r'(?:combine|join|tie) the open[- ]collector outputs so the (?:result|output) is high inside the window', re.I)
COMPARATOR_GROUND = re.compile(r'\b(?:ground|tie to ground) the unused comparator inputs\b', re.I)
SELECTOR_HEAD = re.compile(
    rf'{ASK}\s+a\s+(?:2|two)[- ]to[- ](?:1|one)\s+(?:digital selector|multiplexer)\s+'
    rf'(?:with|using)\s+channel 1 (?:of|from) an? (sn74hc157n) and a {VOLTS}\s+(?:dc\s+)?(?:supply|source)', re.I)
DECODER_HEAD = re.compile(
    rf'{ASK}\s+an?\s+active[- ]low address decoder\s+(?:with|using) an? '
    rf'(sn74hc138n) and a {VOLTS}\s+(?:dc\s+)?(?:supply|source)', re.I)
SELECTOR_PORTS = re.compile(
    r'(?:bring|expose|route)\s+a,?\s+b,?\s+select\s+and ground\s+(?:to|on)\s+'
    rf'a four[- ]pin input (?:header|connector) and y and ground (?:to |on )?{TWO_PIN_OUTPUT}', re.I)
DECODER_PORTS = re.compile(
    r'(?:bring|expose|route)\s+a,?\s+b,?\s+c\s+and ground\s+(?:to|on)\s+'
    r'a four[- ]pin input (?:header|connector) and y0,?\s+y1 and ground\s+'
    r'(?:(?:to|on)\s+)?a three[- ]pin output (?:header|connector)', re.I)
SELECTOR_TRUTH = re.compile(r'select a when select is low and b when (?:select is )?high', re.I)
SELECTOR_ENABLE = re.compile(r'(?:keep|hold) the strobe enabled and ground (?:all )?unused data inputs', re.I)
DECODER_ENABLE = re.compile(r'(?:hold|keep) the decoder enabled and leave the other outputs (?:open|unconnected)', re.I)
DIVIDER_HEAD = re.compile(
    rf'{ASK}\s+a\s+divide[- ]by[- ]two clock breakout (?:with|using) the first flip[- ]flop '
    rf'(?:of|from) an? (sn74hc74n) and a {VOLTS}\s+(?:dc\s+)?(?:supply|source)', re.I)
COUNTER_HEAD = re.compile(
    rf'{ASK}\s+a\s+free[- ]running binary counter breakout (?:with|using) an? (sn74hc161n) '
    rf'(?:and|with) a {VOLTS}\s+(?:dc\s+)?(?:supply|source)', re.I)
CLOCK_INPUT_PORT = (
    rf'(?:bring|expose|route)\s+clock,?\s+active[- ]low clear\s+and ground\s+(?:to|on)\s+{THREE_PIN_INPUT}'
)
DIVIDER_PORTS = re.compile(
    rf'{CLOCK_INPUT_PORT}\s+and q and ground (?:to |on )?{TWO_PIN_OUTPUT}', re.I)
COUNTER_PORTS = re.compile(
    rf'{CLOCK_INPUT_PORT}\s+and qa,?\s+qd,?\s+carry and ground (?:to |on )?'
    r'a four[- ]pin output (?:header|connector)', re.I)
DIVIDER_CONTROL = re.compile(
    r'(?:feed|wire) the inverted output back to d,?\s+hold both presets and the spare clear inactive,?\s+'
    r'and ground the spare clock and data inputs', re.I)
COUNTER_CONTROL = re.compile(
    r'enable counting,?\s+keep parallel load inactive and ground all four parallel inputs', re.I)
TRIM_HEAD = re.compile(
    rf'{ASK}\s+a\s+filtered adjustable divider\s+(?:from|with) a {VOLTS}\s+(?:dc\s+)?(?:supply|source)', re.I)
TRIM_RESISTORS = re.compile(
    rf'(?:use|fit) a {KOHM}\s+potentiometer as the upper rheostat,? with its wiper tied to the tap end,? '
    rf'and a {KOHM}\s+lower resistor', re.I)
TRIM_OUTPUT = re.compile(
    rf'(?:put|place|add) a {NF}\s+capacitor across the lower resistor and (?:expose|bring out) '
    rf'tap and ground on {TWO_PIN_PORT}', re.I)
CAPTURE_HEAD = re.compile(
    rf'{ASK}\s+a\s+two[- ]bit parallel capture breakout\s+(?:with|using) an? (sn74hc165n) '
    rf'and a {VOLTS}\s+(?:dc\s+)?(?:supply|source)', re.I)
CAPTURE_PORTS = re.compile(
    r'(?:bring|expose|route)\s+h,?\s+g,?\s+clock\s+and active[- ]low load\s+(?:to|on)\s+'
    rf'a four[- ]pin input (?:header|connector) and qh and ground (?:to |on )?{TWO_PIN_OUTPUT}', re.I)
CAPTURE_TERMINATION = re.compile(
    r'ground clock inhibit,? serial input and all unused parallel inputs', re.I)
CAPTURE_UNUSED = re.compile(r'leave the complementary output (?:open|unconnected)', re.I)
TIMER_HEAD = re.compile(
    rf'{ASK}\s+a\s+monostable timer breakout (?:with|using) a (tlc555cp) and a {VOLTS}\s+(?:dc\s+)?(?:source|supply)', re.I)
TIMER_TIMING = re.compile(
    rf'(?:use|fit) a {KOHM}\s+timing resistor and a {NF}\s+timing capacitor', re.I)
TIMER_PORT = re.compile(
    r'(?:expose|bring) active[- ]low trigger,? output and ground (?:on|to) a three[- ]pin (?:header|connector)', re.I)
TIMER_CONTROL = re.compile(
    r'(?:hold|keep) reset inactive and leave the control pin (?:open|unconnected)', re.I)
HISTORY_HEAD = re.compile(
    rf'{ASK}\s+a\s+serial history breakout (?:with|using) an? (sn74hc164n) and a {VOLTS}\s+(?:dc\s+)?(?:source|supply)', re.I)
HISTORY_PORTS = re.compile(
    r'(?:bring|expose) data,? clock,? active[- ]low clear and ground (?:to|on) a four[- ]pin input (?:header|connector)'
    r' and qa,? qh and ground (?:to|on) a three[- ]pin output (?:header|connector)', re.I)
HISTORY_CONTROL = re.compile(
    r'(?:feed|wire) data into a,? hold b high and leave the other outputs (?:open|unconnected)', re.I)
HARDWARE_ANCHOR = re.compile(
    r'\b(tlc555cp\b|lm35d[zt]\b|lm1117|(?:lm393|lm2903)p\b|sn74hc(?:00|02|08|14|32|86|74|138|157|161|164|165)n\b)', re.I)
HARDWARE_INTENTS = {
    'lm35dz': {'temperature_sensor','filtered_temperature_sensor'},
    'lm35dt': {'temperature_sensor','filtered_temperature_sensor'},
    'lm1117': {'fixed_ldo'},
    'lm393p': {'comparator_breakout'},
    'lm2903p': {'comparator_breakout'},
    'sn74hc14n': {'schmitt_rc_oscillator','schmitt_button'},
    **{model:{'logic_gate_breakout'} for model in GATE_MODELS.values()},
    'sn74hc00n': {'logic_gate_breakout','nand_latch'},
    'sn74hc138n': {'address_decoder'},
    'sn74hc157n': {'digital_selector'},
    'sn74hc74n': {'clock_divider'},
    'sn74hc161n': {'binary_counter'},
    'sn74hc165n': {'parallel_capture'},
    'sn74hc164n': {'serial_history'},
    'tlc555cp': {'monostable_timer'},
}


@lru_cache(maxsize=1)
def weights():
    return json.loads(Path(__file__).with_name('block_intent_weights.json').read_text())


def classify_block(text):
    model=weights()
    heading = re.split(r'[.!?]\s+', text.strip(), maxsplit=1)[0]
    anchor = HARDWARE_ANCHOR.search(heading)
    compatible = HARDWARE_INTENTS[anchor[1].casefold()] if anchor else None
    if TRIM_HEAD.fullmatch(heading.rstrip('.!?')):
        compatible = {'filtered_adjustable_divider'}
    vocab=set(model['vocabulary'])
    words=[word for word in re.findall(r'[a-z0-9]+',text.casefold()) if word in vocab]
    if not words:
        return 'other'
    scores=[]
    for label,counts in model['counts'].items():
        if compatible is not None and label not in compatible and label != 'other':
            continue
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


def breakout_block(title, part, volts, support, terms, notes, input_header='connector3',
                   output_header='connector2'):
    components = [
        dc_supply(volts, part), dict(ref='U1', part=part), support,
        dict(ref='J1', part=input_header), dict(ref='J2', part=output_header),
    ]
    # Arrange the signal path left to right, below the supply and its support part.
    positions = [(210,125), (620,310), (620,125), (210,360), (980,360)]
    if part in {'sn74hc138n', 'sn74hc157n'}:
        positions = [(210,120), (620,290), (580,120), (210,330), (980,310)]
    elif part in {'sn74hc74n', 'sn74hc161n'}:
        positions = [(300,120), (620,290), (670,120), (210,290), (980,310)]
    for component, (x, y) in zip(components, positions):
        component['position'] = dict(x=x, y=y)
    nets = [dict(name=name, pins=[
        'U1.' + label_pin(part, terminal[3:]) if terminal.startswith('U1.') else terminal
        for terminal in terminals
    ]) for name, terminals in terms.items()]
    return Design(title=title, components=components, nets=nets, notes=notes)


def bypass_capacitor(value):
    capacitance = float(value)
    if not 1 <= capacitance <= 1000:
        raise ValueError('Specify a bypass capacitor from 1 to 1000 nF.')
    return dict(ref='C1', part='capacitor', value=f'{capacitance:g} nF')


def gate_breakout(head, bypass):
    gate, part = (head[index].casefold() for index in (1, 2))
    if GATE_MODELS[gate] != part:
        raise ValueError(f'{part.upper()} is not a {gate.upper()} gate. Choose a matching logic package.')
    unused = [f'U1.{gate}{input_name}' for gate in range(2, 5) for input_name in ('A', 'B')]
    return breakout_block(
        f'{part.upper()} {gate.upper()} breakout', part, float(head[3]),
        bypass_capacitor(bypass[1]),
        {'VCC':['V1.+','U1.VCC','C1.1'],
         'RETURN':['V1.-','U1.GND','C1.2','J1.3','J2.2',*unused],
         'A':['J1.1','U1.1A'], 'B':['J1.2','U1.1B'], 'Y':['U1.1Y','J2.1']},
        ['Drive both inputs with defined logic levels compatible with the selected supply.'],
    )


def comparator_breakout(head, pullup):
    part = head[1].casefold()
    volts = float(head[2])
    resistance = float(pullup[1])
    if not 1 <= resistance <= 100:
        raise ValueError('Specify a pull-up resistor from 1 to 100 kohm.')
    if volts / resistance >= 5:
        raise ValueError('Increase the pull-up resistance so the comparator sinks less than 5 mA.')
    return breakout_block(
        f'{part.upper()} window comparator breakout', part, volts,
        dict(ref='R1', part='resistor', value=f'{resistance:g} kohm'),
        {'VCC':['V1.+','U1.VCC','R1.1'], 'RETURN':['V1.-','U1.GND','J1.4','J2.2'],
         'SIGNAL':['J1.1','U1.1IN+','U1.2IN-'], 'LOWER':['J1.2','U1.1IN-'],
         'UPPER':['J1.3','U1.2IN+'], 'OUTPUT':['U1.1OUT','U1.2OUT','R1.2','J2.1']},
        ['Keep the signal and both references within the common-mode range, with the lower reference below the upper reference.',
         'Provide input source impedance or series protection to limit fault currents.',
         'Confirm output loading and supply bypassing for the physical build.'],
        input_header='connector4',
    )


def selector_breakout(head, bypass):
    unused_inputs = [f'U1.{channel}{signal}' for channel in range(2, 5) for signal in ('A','B')]
    return breakout_block(
        'SN74HC157N two-input selector', head[1].casefold(), float(head[2]), bypass_capacitor(bypass[1]),
        {'VCC':['V1.+','U1.VCC','C1.1'],
         'RETURN':['V1.-','U1.GND','C1.2','J1.4','J2.2','U1.G',*unused_inputs],
         'A':['J1.1','U1.1A'], 'B':['J1.2','U1.1B'], 'SELECT':['J1.3','U1.SEL'], 'Y':['U1.1Y','J2.1']},
        ['The strobe is held low. Select low passes A and select high passes B. Drive A, B and select at compatible logic levels.'],
        input_header='connector4',
    )


def decoder_breakout(head, bypass):
    return breakout_block(
        'SN74HC138N active-low address decoder', head[1].casefold(), float(head[2]), bypass_capacitor(bypass[1]),
        {'VCC':['V1.+','U1.VCC','U1.G1','C1.1'],
         'RETURN':['V1.-','U1.GND','U1.G2A','U1.G2B','C1.2','J1.4','J2.3'],
         'A':['J1.1','U1.A'], 'B':['J1.2','U1.B'], 'C':['J1.3','U1.C'],
         'Y0':['U1.Y0','J2.1'], 'Y1':['U1.Y1','J2.2']},
        ['A is the least significant address bit. Y0 and Y1 are active low; apply defined logic levels to all address inputs.'],
        input_header='connector4', output_header='connector3',
    )


def divider_breakout(head, bypass):
    return breakout_block(
        'SN74HC74N divide-by-two clock', head[1].casefold(), float(head[2]), bypass_capacitor(bypass[1]),
        {'VCC':['V1.+','U1.VCC','U1.1PRE','U1.2PRE','U1.2CLR','C1.1'],
         'RETURN':['V1.-','U1.GND','U1.2CLK','U1.2D','C1.2','J1.3','J2.2'],
         'CLOCK':['J1.1','U1.1CLK'], 'CLEAR_N':['J1.2','U1.1CLR'],
         'FEEDBACK':['U1.1Q_N','U1.1D'], 'DIVIDED':['U1.1Q','J2.1']},
        ['Pulse clear low for a known initial state and hold it high to run.',
         'Drive the clock with a clean logic signal compatible with the supply.'],
    )


def counter_breakout(head, bypass):
    return breakout_block(
        'SN74HC161N free-running binary counter', head[1].casefold(), float(head[2]), bypass_capacitor(bypass[1]),
        {'VCC':['V1.+','U1.VCC','U1.ENP','U1.LOAD','U1.ENT','C1.1'],
         'RETURN':['V1.-','U1.GND','U1.A','U1.B','U1.C','U1.D','C1.2','J1.3','J2.4'],
         'CLOCK':['J1.1','U1.CLK'], 'CLEAR_N':['J1.2','U1.CLR'],
         'QA':['U1.QA','J2.1'], 'QD':['U1.QD','J2.2'], 'CARRY':['U1.RCO','J2.3']},
        ['Pulse clear low to initialize the count. QA is the least significant bit and QD the most significant bit.',
         'Carry is asserted at the terminal count. Drive clock and clear with compatible logic levels.'],
        output_header='connector4',
    )


def filtered_adjustable_divider(head, resistors, output):
    volts, upper, lower, capacitance = map(float, (head[1], resistors[1], resistors[2], output[1]))
    if not 0 < volts <= 24 or not all(isfinite(value) and value > 0 for value in (upper, lower, capacitance)):
        raise ValueError('Provide a DC supply up to 24 V and positive resistance and capacitance values.')
    components = [
        dict(ref='V1', part='dc_source', value=f'{volts:g} V'),
        dict(ref='RV1', part='potentiometer', value=f'{upper:g} kohm'),
        dict(ref='R1', part='resistor', value=f'{lower:g} kohm'),
        dict(ref='C1', part='capacitor', value=f'{capacitance:g} nF'),
        dict(ref='J1', part='connector2'),
    ]
    nets = {
        'SUPPLY':['V1.+','RV1.1'],
        'TAP':['RV1.2','RV1.W','R1.1','C1.1','J1.1'],
        'RETURN':['V1.-','R1.2','C1.2','J1.2'],
    }
    return Design(title='Filtered adjustable voltage divider', components=components,
        nets=[dict(name=name,pins=pins) for name,pins in nets.items()],
        notes=['Use a high-impedance load. The maximum unloaded tap voltage is the supply voltage.',
               'The wiper is tied to the tap end. Check resistance, power and wiper current for the selected potentiometer.'])


def capture_breakout(head, bypass):
    return breakout_block(
        'SN74HC165N two-bit parallel capture', head[1].casefold(), float(head[2]), bypass_capacitor(bypass[1]),
        {'VCC':['V1.+','U1.VCC','C1.1'],
         'RETURN':['V1.-','U1.GND','U1.CLK_INH','U1.SER',*(f'U1.{pin}' for pin in 'ABCDEF'),'C1.2','J2.2'],
         'H':['J1.1','U1.H'], 'G':['J1.2','U1.G'], 'CLOCK':['J1.3','U1.CLK'],
         'LOAD_N':['J1.4','U1.SH_LD'], 'QH':['U1.QH','J2.1']},
        ['Apply a common ground at J2.2. Drive the input signals at logic levels compatible with the supply.',
         'Pulse load low, bring it high, then sample H before clocking out G.'],
        input_header='connector4',
    )


def timer_breakout(head, timing):
    part = head[1].casefold()
    volts = float(head[2])
    resistance, capacitance = map(float, timing.groups())
    if not 5 <= volts <= 15:
        raise ValueError('The documented TLC555 monostable circuit uses a supply from 5 to 15 V.')
    if not all(isfinite(v) and v > 0 for v in (resistance, capacitance)):
        raise ValueError('Provide positive timing resistance and capacitance.')
    if 1.1 * resistance * capacitance * 1e-6 < 1e-6:
        raise ValueError('Choose timing values that yield a pulse of at least one microsecond.')
    terms = {'VDD':['V1.+','U1.8','U1.4','R1.1'], 'RETURN':['V1.-','U1.1','C1.2','J1.3'],
             'TIMING':['R1.2','C1.1','U1.6','U1.7'], 'TRIGGER_N':['J1.1','U1.2'],
             'OUTPUT':['U1.3','J1.2']}
    components = [
        dc_supply(volts, part), dict(ref='U1',part=part),
        dict(ref='R1',part='resistor',value=f'{resistance:g} kohm'),
        dict(ref='C1',part='capacitor',value=f'{capacitance:g} nF'),
        dict(ref='J1',part='connector3'),
    ]
    for component, (x,y) in zip(components, ((210,125),(570,390),(210,510),(570,630),(980,350))):
        component['position'] = dict(x=x,y=y)
    return Design(title='TLC555CP triggered monostable', components=components,
        nets=[dict(name=name,pins=pins) for name,pins in terms.items()],
        notes=['Drive trigger from a defined high level and return it high before the timing interval ends.',
               'Review supply bypassing, the control pin and output loading for the physical build.'])


def history_breakout(head, bypass):
    return breakout_block(
        'SN74HC164N serial history breakout', head[1].casefold(), float(head[2]), bypass_capacitor(bypass[1]),
        {'VCC':['V1.+','U1.VCC','U1.B','C1.1'],
         'RETURN':['V1.-','U1.GND','C1.2','J1.4','J2.3'],
         'DATA':['J1.1','U1.A'], 'CLOCK':['J1.2','U1.CLK'], 'CLEAR_N':['J1.3','U1.CLR'],
         'QA':['U1.QA','J2.1'], 'QH':['U1.QH','J2.2']},
        ['With B held high, A determines the bit shifted in on a rising clock edge.',
         'Drive the inputs at compatible logic levels and pulse clear low to initialize the register.'],
        input_header='connector4', output_header='connector3',
    )


def parse_topology_block(prompt):
    clauses=re.split(r'[.!?]\s+',prompt.strip().rstrip('.!?'))
    if len(clauses) not in {2,3,4,5}:
        return None
    first=clauses[0]
    # Require an identifiable hardware anchor before applying the trained classifier.
    anchor = HARDWARE_ANCHOR.search(first)
    if not anchor and not TRIM_HEAD.fullmatch(first):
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
    if label == 'logic_gate_breakout' and len(clauses) == 4:
        head = GATE_BREAKOUT_HEAD.fullmatch(first)
        bypass = GATE_BYPASS.fullmatch(clauses[1])
        if head and bypass and GATE_PORTS.fullmatch(clauses[2]) and GATE_UNUSED.fullmatch(clauses[3]):
            return gate_breakout(head, bypass)
    if label == 'comparator_breakout' and len(clauses) == 4:
        head = COMPARATOR_HEAD.fullmatch(first)
        pullup = COMPARATOR_PULLUP.fullmatch(clauses[1])
        if head and pullup and COMPARATOR_WINDOW.fullmatch(clauses[3]) and COMPARATOR_PORTS.fullmatch(clauses[2]):
            return comparator_breakout(head, pullup)
        if re.search(r'\b(?:lm393p|lm2903p)\b', first, re.I) and COMPARATOR_GROUND.search(clauses[3]):
            raise ValueError('Specify separate current-limited biases for the unused comparator inputs. Direct grounding is unsuitable.')
    if label == 'digital_selector' and len(clauses) == 5:
        head = SELECTOR_HEAD.fullmatch(first)
        bypass = GATE_BYPASS.fullmatch(clauses[1])
        if (head and bypass and SELECTOR_PORTS.fullmatch(clauses[2]) and
                SELECTOR_TRUTH.fullmatch(clauses[3]) and SELECTOR_ENABLE.fullmatch(clauses[4])):
            return selector_breakout(head, bypass)
    if label == 'address_decoder' and len(clauses) == 4:
        head = DECODER_HEAD.fullmatch(first)
        bypass = GATE_BYPASS.fullmatch(clauses[1])
        if head and bypass and DECODER_PORTS.fullmatch(clauses[2]) and DECODER_ENABLE.fullmatch(clauses[3]):
            return decoder_breakout(head, bypass)
    if label == 'clock_divider' and len(clauses) == 4:
        head = DIVIDER_HEAD.fullmatch(first)
        bypass = GATE_BYPASS.fullmatch(clauses[1])
        if head and bypass and DIVIDER_PORTS.fullmatch(clauses[2]) and DIVIDER_CONTROL.fullmatch(clauses[3]):
            return divider_breakout(head, bypass)
    if label == 'binary_counter' and len(clauses) == 4:
        head = COUNTER_HEAD.fullmatch(first)
        bypass = GATE_BYPASS.fullmatch(clauses[1])
        if head and bypass and COUNTER_PORTS.fullmatch(clauses[2]) and COUNTER_CONTROL.fullmatch(clauses[3]):
            return counter_breakout(head, bypass)
    if label == 'filtered_adjustable_divider' and len(clauses) == 3:
        head = TRIM_HEAD.fullmatch(first)
        resistors = TRIM_RESISTORS.fullmatch(clauses[1])
        output = TRIM_OUTPUT.fullmatch(clauses[2])
        if head and resistors and output:
            return filtered_adjustable_divider(head, resistors, output)
    if label == 'parallel_capture' and len(clauses) == 5:
        head = CAPTURE_HEAD.fullmatch(first)
        bypass = GATE_BYPASS.fullmatch(clauses[1])
        if (head and bypass and CAPTURE_PORTS.fullmatch(clauses[2]) and
                CAPTURE_TERMINATION.fullmatch(clauses[3]) and CAPTURE_UNUSED.fullmatch(clauses[4])):
            return capture_breakout(head, bypass)
    if label == 'monostable_timer' and len(clauses) == 4:
        head = TIMER_HEAD.fullmatch(first)
        timing = TIMER_TIMING.fullmatch(clauses[1])
        if head and timing and TIMER_PORT.fullmatch(clauses[2]) and TIMER_CONTROL.fullmatch(clauses[3]):
            return timer_breakout(head, timing)
    if label == 'serial_history' and len(clauses) == 4:
        head = HISTORY_HEAD.fullmatch(first)
        bypass = GATE_BYPASS.fullmatch(clauses[1])
        if head and bypass and HISTORY_PORTS.fullmatch(clauses[2]) and HISTORY_CONTROL.fullmatch(clauses[3]):
            return history_breakout(head, bypass)
    return None

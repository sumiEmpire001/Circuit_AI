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
    lower,upper=CATALOG[part]['supply_range']
    if not lower<=volts<=min(upper,24):
        raise ValueError(f'Input for {CATALOG[part]["mpn"]} must be within its supported single-supply range.')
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


def parse_topology_block(prompt):
    clauses=re.split(r'[.!?]\s+',prompt.strip().rstrip('.!?'))
    if len(clauses) not in {2,3}:
        return None
    first=clauses[0]
    # Require an identifiable hardware anchor before applying the trained classifier.
    if not re.search(r'\b(?:lm(?:35d[zt]|1117)|sn74hc00n)',first,re.I):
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
    return None

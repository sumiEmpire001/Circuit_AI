"""Rebuild JSONL locally with python -m training.section5.train --out /path/to/records.jsonl.gz."""
from functools import lru_cache
from random import Random
from app.design import check_design
from app.constraint_parser import UNIT_FAMILIES
from training.section5.families import PLAN, MODULES, source, station

INTRO = ("I have","I've got","My parts are","Parts:","Components:","On my bench:",
         "Use these parts:","I have these:","I hav","My components are")
ACTIONS = ('Show','Monitor','Measure','Please check','I want to see','Display','Track',
           'Tell me','Could you show me','Can you measure','I need to know','Help me monitor')
JOINS = ('Join','Connect','Link','Wire','Tie','Group','Please join','Please connect')
FIX = ('Restore','Reconnect','Repair the missing link between','Put back the connection between')
NAMES = {'dc_source':'DC source','dc_motor':'DC motor','arduino_uno':'Arduino Uno R3',
         'connector2':'two-pin connector','connector3':'three-pin connector','led':'LED'}


@lru_cache(maxsize=22000)
def target(key,index):
    d = source(key,index)
    if len(d.components)<5 or check_design(d)['errors']:
        raise ValueError((key,index))
    parts = {c.ref:[c.part,c.value.split()[0] if c.part=='led' else c.value if c.part in UNIT_FAMILIES else ''] for c in d.components}
    nets = [n.pins for n in d.nets]
    constraints = ['Isolated low voltage only. Verify ratings and pin markings before use.',*d.notes]
    if key.startswith('esp_'):
        constraints.append('USB-powered ESP32-DevKitC V4, 3.3 V logic. Confirm ADC range and attenuation.')
    if key.startswith('room_') or key=='split_lights':
        constraints.append('Household model on a DC bench only. Never connect to mains.')
    if key in MODULES:
        parts['U1'][1]='USB powered'
    return parts,nets,constraints


def describe(ref,spec):
    part,value = spec
    return ' '.join(filter(None,[ref,value,NAMES.get(part,part)]))


def sample(key,index,rng,category):
    parts,nets,constraints = target(key,index)
    intro = rng.choice(INTRO)
    if key in MODULES:
        topic,items = station(key,index)
        # Keep the order of sensors stable so reference designators agree.
        inventory = rng.choice([', '.join(items),', '.join(items[:-1])+' and '+items[-1],
                                items[0]+' with '+', '.join(items[1:])])
        goal = rng.choice(ACTIONS)+' '+rng.choice(['','the '])+topic
        clauses = [('inventory',intro+' '+inventory),('goal',goal)]
        mode = 'synthesize'
    else:
        items = [describe(r,p) for r,p in parts.items()]
        rng.shuffle(items)
        clauses = [('inventory',intro+' '+', '.join(items))]
        ordered = list(nets)
        rng.shuffle(ordered)
        mode = 'wire'
        missing = None
        if category=='fault_correction':
            mode = 'restore'
            # Remove a single member of a net and supply the intended reconnection.
            i = rng.randrange(len(ordered))
            group = list(ordered.pop(i))
            rng.shuffle(group)
            missing = group[:2]
            if len(group)>2:
                ordered.append(group[1:])
        for net in ordered:
            pins = list(net)
            rng.shuffle(pins)
            sep = rng.choice([' and ',' to ',' with ']) if len(pins)==2 else ', '
            clauses.append(('join',rng.choice(JOINS)+' '+sep.join(pins)))
        if missing:
            clauses.append(('repair',rng.choice(FIX)+' '+' and '.join(missing)))
    return dict(prompt='. '.join(s for _,s in clauses)+'.',roles=[r for r,_ in clauses],
                components=parts,nets=nets,constraints=constraints,expected=mode)


def rows():
    seen = set()
    for category,(size,names) in PLAN.items():
        families = names.split()
        train = families[:-2]
        for split,keys,quota in [('train',train,8*size//10),('validation',families[-2:-1],size//10),
                                 ('test',families[-1:],size//10)]:
            rng = Random(5167+sum(map(ord,category+split)))
            for number in range(quota):
                key = keys[number%len(keys)]
                for _ in range(1000):
                    record = sample(key,rng.randrange(900) if key in MODULES or key.startswith(('esp_', 'rc_', 'rl_', 'rlc_', 'fused_led')) else rng.randrange(32),rng,category)
                    token = record['prompt'].casefold()
                    if token not in seen:
                        seen.add(token)
                        break
                else:
                    raise ValueError(('exhausted unique prompts',key))
                yield dict(category=category,split=split,family=key,**record)

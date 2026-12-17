"""Assemble sentence roles learned from local briefs, with strict payload checks."""
from functools import cache
import json
from pathlib import Path
import re

from app.constraint_parser import connected_nets, parse_component
from app.design import Design, check_design

WEIGHTS = Path(__file__).with_name('brief_roles.json')
ENDPOINT = re.compile(r'\b[A-Za-z]+\d+\.[A-Za-z0-9_+-]+')
START = re.compile(r"^(?:i have these:|i have|i've got|my parts are|parts:|components:|on my bench:|use these parts:|i hav|my components are)\s+",re.I)
LINK = re.compile(r'^(?:please )?(connect|link|join|wire|tie|group|restore|reconnect|repair the missing link between|put back the connection between)\s+',re.I)


def features(sentence):
    text = ENDPOINT.sub(' terminal ',sentence.lower())
    words = re.findall(r'[a-z]+',text)
    return tuple(dict.fromkeys(words[:5]+['first_'+words[0]]+
                 (['list'] if ',' in text else [])+(['pin'] if 'terminal' in words else []))) if words else ()


@cache
def model():
    return json.loads(WEIGHTS.read_text())


def role(sentence):
    weights = model()
    ids = features(sentence)
    scores = {label:sum(terms.get(w,0) for w in ids) for label,terms in weights.items()}
    a,b = sorted(scores,key=scores.get,reverse=True)[:2]
    return a if scores[a]-scores[b] > 0.25 else None


def read_brief(prompt):
    text = ' '.join(prompt.strip().split()).rstrip('.?!')
    if not START.match(text) or not re.search(r'\.\s+',text):
        return None
    lines = re.split(r'\.\s+',text)
    if role(lines[0]) != 'inventory':
        return None
    inventory = START.sub('',lines[0])
    if len(lines)==2 and role(lines[1])=='goal':
        from app.nano_modules import parse_nano_modules
        from app.sensor_intent import classify
        goal = lines[1].lower()
        if classify(goal) and not ENDPOINT.search(inventory):
            return parse_nano_modules(goal+' using '+inventory)
    if not LINK.match(lines[1]) or not ENDPOINT.search(lines[1]):
        return None
    parts = {}
    for item in inventory.split(','):
        ref,sep,description = item.strip().partition(' ')
        if not sep or not re.fullmatch(r'[A-Za-z]+\d+',ref) or ref.upper() in parts:
            raise ValueError('Give each part a unique reference followed by its value and component name.')
        description = re.sub(r'^is (?:an? )?', '', description, flags=re.I)
        part = parse_component(description+' named '+ref)
        if part['part'] in ('ac_source','transformer'):
            raise ValueError('Specify an isolated low-voltage circuit with verified ratings and terminals.')
        parts[ref.upper()] = part
    claims = []
    repairs = []
    for line in lines[1:]:
        match = LINK.match(line)
        label = role(line)
        if not match or label not in ('join','repair'):
            raise ValueError('Specify every connection with a verb and pin references.')
        is_repair = match[1].lower().startswith(('restore','reconnect','repair','put back'))
        if (label=='repair') != is_repair:
            raise ValueError('Clarify which connection to restore.')
        pins = re.split(r'\s*,\s*|\s+(?:and|to|with)\s+',line[match.end():],flags=re.I)
        if not all(ENDPOINT.fullmatch(p) for p in pins):
            raise ValueError('Check pin references. Use D1.A or R1.2 for each terminal.')
        claims.append((None,pins))
        if is_repair:
            repairs.append('Restored the requested connection between '+' and '.join(pins)+'.')
    notes = ['Explicit low-voltage draft. Verify ratings, polarity, interface levels and protection.']+repairs
    if any(c['part']=='esp32_devkitc_v4' for c in parts.values()):
        notes.append('ESP32-DevKitC V4 uses 3.3 V signals. Verify the board supply and ADC range.')
    design = Design(title='Pin connections',components=list(parts.values()),
                    nets=connected_nets(claims,parts),notes=notes)
    errors = check_design(design)['errors']
    if errors:
        raise ValueError(errors[0]['message'])
    return design

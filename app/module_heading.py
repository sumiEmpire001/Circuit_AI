"""Local, supervised classification for module names with model-number guards."""
from functools import lru_cache
import json
from math import log
from pathlib import Path
import re

GUARDS = {
    'water_level_analog':r'\bwater\b.*\blevel\b',
    'hc_sr501':r'\bhc[ -]?sr501\b',
    'hc_sr04':r'\bhc[ -]?sr04\b',
    'mq6_module':r'\bmq[ -]?6\b',
    'ir_flame_module':r'(?=.*\bflame\b)(?=.*\b(?:ir|infrared)\b)',
    'hw484_optional':r'\bhw[ -]?484\b',
    'dht22_bare':r'(?=.*\bdht22\b)(?=.*\b(?:bare|(?:four|4)[ -]pin)\b)',
    'sg90_external':r'\bsg90\b',
    'relay_5v_3v3_input':r'(?=.*\brelay\b)(?=.*\b5\s*v\b)',
    'buzzer_bare':r'\bbuzzer\b',
}


def heading_tokens(text):
    return re.findall(r'[a-z0-9]+',text.casefold())


@lru_cache(maxsize=1)
def weights():
    return json.loads(Path(__file__).with_name('module_heading_weights.json').read_text())


def classify_heading(text):
    normalized = text.casefold()
    candidates = {part for part,rule in GUARDS.items() if re.search(rule,normalized)}
    if len(candidates)!=1 or re.search(r'\b(?:not|without|instead|versus|or)\b',normalized):
        return None
    words=heading_tokens(normalized)
    if not words or len(words)>14:
        return None
    data=weights()
    known=[word for word in words if word in data['vocabulary']]
    if len(known)<2:
        return None
    scores=sorted(((sum(log((counts.get(word,0)+0.5)/(data['totals'][label]+0.5*len(data['vocabulary'])))
                        for word in known),label) for label,counts in data['counts'].items()), reverse=True)
    if scores[0][1] in candidates and scores[0][0]-scores[1][0] >= 0.6:
        return scores[0][1]
    return None

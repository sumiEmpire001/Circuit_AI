"""Local goal classifier. The inventory never contributes to the prediction."""
from functools import cache
import json
from pathlib import Path
import re

WEIGHTS = Path(__file__).with_name('sensor_intent.json')
SEPARATOR = re.compile(r'\s+(?:using|with|built from)\s+|[.;]\s*(?:i have|parts:|use|components:)\s+')
CONTEXT = set('in at the my our a an this room office basement garage workshop greenhouse house kitchen garden outside today now here there gets is it becomes how can could would you i like want to please me help'.split())


@cache
def load():
    return json.loads(WEIGHTS.read_text())


def classify(goal):
    if not re.fullmatch(r'[a-z ]{3,180}', goal):
        return None
    model = load()
    scores = dict.fromkeys(model['labels'], 0.0)
    evidence = set()
    for word in sorted(set(goal.split())):
        weights = model['weights'].get(word)
        if weights is None:
            if word not in CONTEXT and word not in model['neutral']:
                return None
            continue
        # Reject competing topics even when one dominates the total score.
        if max(weights) - min(weights) > 0.6:
            evidence.add(model['labels'][weights.index(max(weights))])
        for label, weight in zip(scores, weights):
            scores[label] += weight
    first, second = sorted(scores, key=scores.get, reverse=True)[:2]
    if evidence == {first} and scores[first] - scores[second] >= 0.9:
        return first


def interpret(prompt):
    fields = SEPARATOR.split(' '.join(prompt.lower().split()), maxsplit=1)
    if len(fields) != 2:
        return None
    goal, inventory = fields
    subject = classify(goal)
    if not subject:
        return None
    action = 'show' if re.search(r'\b(show|see|display)\b', goal) else 'monitor'
    return f'{action} {subject}', inventory.removesuffix('?'), goal

"""Run python -m training.language.train from the project root (NumPy for training only)."""
import hashlib
import json
from pathlib import Path

import numpy as np

from app.nano_modules import parse_nano_modules
from app.sensor_intent import WEIGHTS

TOPICS = {
    'temperature': ('LM35DZ', 'temperature|room temperature|how hot it gets|how cold it is|the heat|how warm it is|ambient temperature|how chilly it gets|air temperature|how cool it gets'),
    'distance': ('HC-SR04', 'distance|how far things are|the gap|the range|object distance|how close things are|the distance to a wall|how far away objects are|clearance|proximity'),
    'water level': ('KS0048', 'water|water level|a leak|water leaks|flooding|water in a tray|rain water|a spill|rising water|the water depth'),
    'soil moisture': ('KS0349 soil moisture', 'soil moisture|how damp the soil is|dry soil|moisture in a plant pot|how wet the soil gets|soil dryness|moisture in the dirt|damp earth|moisture in soil|potting soil moisture'),
    'noise': ('KS0349 analog sound', 'noise|how loud it is|sound levels|the noise level|loud sounds|ambient noise|how noisy it gets|sound intensity|loudness|how quiet it is'),
    'light': ('KS0349 photocell', 'light|how bright it is|the brightness|daylight|ambient light|how dark it gets|illumination|light intensity|how dim it is|the light level'),
}
REQUESTS = ('show me','please check','can you measure','i want to track','let me see',
            'could you monitor','help me detect','tell me','i need to know','display')
LINKS = (' using ', ' with ', '. I have ', '. Parts: ', ' built from ')


def inventories(sensor):
    for i in range(15):
        board = ('Arduino Nano','Arduino Uno R3')[i % 2]
        pin = f'on A{i%4}' if sensor != 'HC-SR04' else f'TRIG D{2+i%5} ECHO D{7+(i//5+i)%5}'
        if sensor == 'LM35DZ' and i % 3 == 1:
            part = 'LM35DT'
        else:
            part = sensor
        extra = ('button and KS0349 active buzzer', 'red LED on D12 via 330 ohm resistor',
                 'KS0349 analog rotation and pushbutton', 'green LED on D12 via 470 ohm resistor',
                 'KS0349 active buzzer and KS0349 analog rotation')[i%5]
        yield f'{board}, {part} {pin}, KS0061, {extra}'


def examples():
    for label,(sensor,phrases) in TOPICS.items():
        for i, inventory in enumerate(inventories(sensor)):
            design = parse_nano_modules(inventory)
            assert len({part.part for part in design.components}) == 5
            for request in REQUESTS:
                for phrase in phrases.split('|'):
                    goal = request+' '+phrase
                    yield goal+LINKS[i%5]+inventory+'.', goal, label


def fit(rows):
    labels = sorted(TOPICS)
    pairs = sorted(set((goal,label) for _,goal,label in rows))
    contexts = set('air are away depth dirt earth levels object objects plant pot potting rising room things tray wall'.split())
    words = {word for goal,_ in pairs for word in goal.split()}
    vocab = sorted(w for w in words-contexts
                   if len({label for goal,label in pairs if w in goal.split()}) == 1)
    # Each unique goal has equal multiplicity across inventories. Aggregate
    # duplicates for fitting so the model cannot memorize part numbers.
    x = np.array([[float(w in goal.split()) for w in vocab] for goal,_ in pairs])
    y = np.eye(len(labels))[[labels.index(label) for _,label in pairs]]
    weights = np.zeros((len(vocab),len(labels)))
    for _ in range(350):
        logits = x @ weights
        exp = np.exp(logits-logits.max(axis=1,keepdims=True))
        probs = exp/exp.sum(axis=1,keepdims=True)
        weights += 4*(x.T @ (y-probs)/len(x) - 0.0005*weights)
    return dict(labels=labels,neutral=sorted(words - set(vocab)),weights=dict(zip(vocab,weights.round(5).tolist())))


if __name__ == '__main__':
    rows = list(examples())
    assert len({p for p,_,_ in rows}) == len(rows) == 9000
    model = fit(rows)
    WEIGHTS.write_text(json.dumps(model,sort_keys=True,indent=1)+'\n')
    from app.sensor_intent import interpret
    correct = sum(bool((r:=interpret(p)) and r[0].split(' ',1)[1]==label) for p,_,label in rows)
    manifest = dict(prompts=len(rows), distinct_goals=len({g for _,g,_ in rows}),
                    inventories=len({s for sensor,_ in TOPICS.values() for s in inventories(sensor)}),
                    training_goal_matches=correct, sha256=hashlib.sha256(json.dumps(rows).encode()).hexdigest())
    Path(__file__).with_name('manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(manifest)

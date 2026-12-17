"""After fitting, check the assembled system and separate held-out wording."""
from app.circuitlm import draft_local
from app.nano_modules import parse_nano_modules
from app.sensor_intent import classify
from training.language.train import examples
from training.prompt_scale.train import build

# Never import this file from the trainer.
UNSEEN = {
    'temperature': ['is the garage cold','how chilly is my kitchen','track warmth in my house'],
    'noise': ['how noisy is our workshop','please check sound in here','how loud is it outside'],
    'light': ['is it dim in here','how sunny is it','monitor daylight in the office'],
    'distance': ['how close is the wall','check clearance in the garage','measure the gap here'],
    'soil moisture': ['is my garden soil wet','how dry is the potting soil','does my plant need watering'],
    'water level': ['check the basement for leaks','monitor flooding in my house','detect a spill here'],
}


def graph(design):
    return ([(c.ref,c.part,c.value) for c in design.components],
            sorted(sorted(n.pins) for n in design.nets))


if __name__ == '__main__':
    rows = list(examples())
    all_prompts = {p.casefold() for p,_,_ in rows} | {r['prompt'].casefold() for r in build()}
    print('Combined unique prompts:',len(all_prompts))
    assert len(all_prompts) == 10000
    train_goals = {g for _,g,_ in rows}
    unseen = [(q,label) for label,qs in UNSEEN.items() for q in qs]
    assert all(q not in train_goals for q,_ in unseen)
    misses = [(q,label,classify(q)) for q,label in unseen if classify(q)!=label]
    print('Unseen goal misses:',len(misses),'of',len(unseen),misses)
    # Self-consistency only. The browser fixtures supply independent pin truth.
    from app.sensor_intent import SEPARATOR
    expected = {}
    for prompt,_,_ in rows:
        inventory = SEPARATOR.split(prompt.lower(),maxsplit=1)[1]
        if inventory not in expected:
            expected[inventory] = graph(parse_nano_modules(inventory,infer=False))
        assert graph(draft_local(prompt)) == expected[inventory], prompt
    print('Graph consistency:',len(rows))

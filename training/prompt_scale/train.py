"""Generate and train the first 1,000 component-grounded CircuitLM prompts."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

from app.prompt_synthesis import RECIPES, model_tokens, prompt_sections, read_inventory, recipe_design, recipe_variant

ROOT = Path(__file__).resolve().parents[2]
SETTINGS = Path(__file__).resolve().parent
DESCRIPTIONS = {
    'dc_source':'DC source','connector2':'two-pin connector','connector3':'three-pin connector',
    'resistor':'resistor','inductor':'inductor','capacitor':'capacitor','arduino_uno':'Arduino Uno R3',
    'pushbutton':'pushbutton','potentiometer':'potentiometer','fuse':'fuse','switch':'switch',
    'led':'LED','diode':'diode','dc_motor':'brushed DC motor',
}
GOALS = {
    'rc_low': ('RC low pass filter','RC filter that keeps low frequencies','RC signal smoothing circuit',
               'RC filter that attenuates high frequencies','RC filter that passes low frequencies'),
    'rc_high': ('RC high pass filter','RC filter that keeps high frequencies','RC filter that blocks DC',
                'RC filter that rejects low frequencies','RC filter that passes high frequencies'),
    'rl_low': ('RL low pass filter','RL filter that keeps low frequencies','RL signal smoothing circuit',
               'RL filter that attenuates high frequencies','RL filter that passes low frequencies'),
    'rl_high': ('RL high pass filter','RL filter that keeps high frequencies','RL filter that blocks DC',
                'RL filter that rejects low frequencies','RL filter that passes high frequencies'),
    'rlc_low': ('damped RLC low pass filter','RLC filter that keeps low frequencies','RLC signal smoothing circuit',
                'damped RLC filter that attenuates high frequencies','RLC filter that passes low frequencies'),
    'button_low': ('Arduino Uno active low D2 button','Arduino button input D2 with pull up',
                   'D2 button that goes low when pressed','Arduino D2 pull up pushbutton','D2 active low button input'),
    'button_high': ('Arduino Uno active high D2 button','Arduino button input D2 with pull down',
                    'D2 button that goes high when pressed','Arduino D2 pull down pushbutton','D2 active high button input'),
    'pot_read': ('Arduino Uno filtered potentiometer on A0','A0 filtered pot wiper input',
                 'Arduino A0 wiper smoothing filter','read a filtered potentiometer at A0','smooth pot wiper signal at A0'),
    'fused_led': ('fused switched LED indicator','LED indicator on a manual switch with fuse',
                  'fused LED switch circuit','manual switched LED with fuse protection','LED on a switch and fuse'),
    'fused_motor': ('fused manual DC motor switch with flyback protection','DC motor switch with fuse and flyback',
                    'fused motor switch with freewheel diode','manual fused switch for motor with flyback',
                    'motor switch with flyback diode and fuse'),
}
RESISTANCE = (1, 1.2, 1.5, 1.8, 2.2, 2.7, 3.3, 3.9, 4.7, 5.6)
CAPACITANCE = (10, 15, 22, 27, 33, 39, 47, 68, 82, 100)
INDUCTANCE = (1, 1.5, 2.2, 3.3, 4.7, 6.8, 8.2, 10, 15, 22)
VOLTAGE = (3, 3.3, 4.5, 5, 5.5, 6, 7.5, 8, 9, 12)
FUSE = (100, 125, 150, 160, 200, 250, 315, 400, 500, 630)
COLORS = ('red','green','blue','amber','yellow','white','red','blue','amber','green')


def material(label, index, bypass):
    volts = 5 if label in {'button_low','button_high','pot_read'} else VOLTAGE[index]
    parts = {
        'dc_source':f'{volts} V',
        'resistor':f'{RESISTANCE[index]} kohm',
        'capacitor':f'{CAPACITANCE[index]} nF',
        'inductor':f'{INDUCTANCE[index]} mH',
        'potentiometer':f'{RESISTANCE[index]+4.7:g} kohm',
        'fuse':f'{FUSE[index]} mA',
        'led':COLORS[index],
    }
    required,_ = recipe_variant(label,bypass)
    return {ref:f'{parts.get(part,"")} {DESCRIPTIONS[part]}'.strip() for ref,part in required.items()}


def example(label, index, style):
    bypass = label in {'button_low','button_high'} and index>=5
    items = material(label,index,bypass)
    goal = GOALS[label][(style+index)%5]
    if bypass:
        goal += ' and a supply bypass capacitor'
    values = ', '.join(items.values())
    named = ', '.join(f'{name} named {ref}' for ref,name in items.items())
    row_list = '\n'.join(f'- {name}' for name in items.values())
    referenced = '\n'.join(f'{ref}: {name}' for ref,name in reversed(list(items.items())))
    _,nets = recipe_variant(label,bypass)
    connected = '\n'.join(f'Connect {", ".join(pins.split())} on net {name}.'
                          for name,pins in nets.items())
    form = (
        f'Draw {goal} using {values}.',
        f'Make {goal} with these parts: {named}.',
        f'Goal: {goal}\nParts: {values}',
        f'Components:\n{row_list}\nFunction: {goal}',
        f'Purpose: {goal}\nBOM:\n{referenced}',
        f'I would like {goal}, using {named}.',
        f'Parts: {named}\nGoal: {goal}',
        f'Draft {goal}\nComponents:\n{referenced}',
        f'Goal: {goal}\nParts: {named}\nWiring:\n{connected}',
        f'Components:\n{referenced}\nPurpose: {goal}\nConnections:\n{connected}',
    )[style]
    # The net groups are present in every supervised record, even when omitted from the prompt.
    _, inventory, _ = prompt_sections(form)
    design = recipe_design(label,read_inventory(inventory))
    return {'id':f'{label}_{index:02d}_{style:02d}', 'family':label, 'style':style, 'prompt':form,
            'components':[c.model_dump(exclude_none=True) for c in design.components],
            'nets':{n.name:n.pins for n in design.nets}}


def build():
    return [example(label,index,style) for label in RECIPES for index in range(10) for style in range(10)]


def train(rows):
    counts = defaultdict(Counter)
    for row in rows:
        goal,_,_ = prompt_sections(row['prompt'])
        counts[row['family']].update(model_tokens(goal))
    return dict(version=1,documents=len(rows),counts=counts,
                totals={key:sum(value.values()) for key,value in counts.items()},
                vocabulary=sorted({token for value in counts.values() for token in value}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--corpus',type=Path,help='Optional generated JSON Lines export')
    args = parser.parse_args()
    rows = build()
    if len(rows)!=1000 or len({r['prompt'] for r in rows})!=1000:
        raise ValueError('The first batch must contain 1,000 distinct prompts.')
    if any(len(row['components']) < 5 for row in rows):
        raise ValueError('Every example must contain at least five components.')
    data = ''.join(json.dumps(row,separators=(',',':'))+'\n' for row in rows).encode()
    model = json.dumps(train(rows),indent=2)+'\n'
    (ROOT/'app/prompt_synthesis_weights.json').write_text(model)
    manifest = dict(prompts=len(rows),family_counts=Counter(r['family'] for r in rows),
                    configurations_per_family=10,explicit_wiring_prompts=sum(r['style']>=8 for r in rows),
                    min_components=min(len(r['components']) for r in rows),
                    component_counts=Counter(len(r['components']) for r in rows),
                    corpus_sha256=hashlib.sha256(data).hexdigest(),
                    weights_sha256=hashlib.sha256(model.encode()).hexdigest())
    (SETTINGS/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    if args.corpus:
        args.corpus.write_bytes(data)
    print(f"Trained on {len(rows)} prompts across {len(RECIPES)} circuit families.")


if __name__ == '__main__':
    main()

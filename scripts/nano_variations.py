"""Seeded coverage of channel routing. This does not score semantic accuracy."""
from collections import Counter
from random import Random

from app.multi_api import automatic_design, result_for
from scripts.routing_stress import snapshot
from scripts.routing_measurement import measure


def main():
    rng = Random(4816)
    tally = Counter()
    for i in range(60):
        analog = rng.sample(['KS0048','LM35DT','LM35DZ','KS0349 analog rotation',
                             'KS0349 analog sound','KS0349 photocell'],rng.randint(1,6))
        digital = rng.sample(['HC-SR04','pushbutton','green LED via 330 ohm resistor',
                              'red LED via 220 ohm resistor','5V active-high buzzer module with driver'],
                             rng.randint(1,5))
        parts = analog+digital+(['I2C 16x2 LCD'] if i%2 else [])
        rng.shuffle(parts)
        prompt = 'Classic Nano with '+', '.join(parts)
        result = result_for(automatic_design(prompt))
        nets = {n['name']:n['pins'] for n in result['design']['nets']}
        geo = measure(snapshot(result['image']['svg']),nets)
        assert not result['validation']['errors'],prompt
        assert geo['strict_failures']=={'5V':['label only'],'GND':['label only']},prompt
        assert geo['undotted_crossings']==0,prompt
        tally.update(circuits=1,signals=geo['strict_passed'])
    print(dict(tally))


if __name__=='__main__':
    main()

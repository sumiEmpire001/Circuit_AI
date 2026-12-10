"""Parse an explicit Nano water-alarm brief with grounded module and pin names."""
import re

from app.design import Design

INVENTORY = (
    (r'(?:classic )?5 v arduino nano', 'U1', 'arduino_nano_classic', 'USB powered'),
    (r'three-pin analog water sensor module with s, \+, and - pins', 'S1', 'water_level_analog', ''),
    (r'16x2 i2c lcd module with sda, scl, vcc, and gnd pins', 'LCD1', 'lcd1602_i2c_5v', ''),
    (r'red led', 'D1', 'led', 'Red'),
    (r'green led', 'D2', 'led', 'Green'),
    (r'220 ohm resistor for the red led', 'R1', 'resistor', '220 ohm'),
    (r'220 ohm resistor for the green led', 'R2', 'resistor', '220 ohm'),
    (r'three-pin 5 v active buzzer module with a built-in driver and an active-high signal input',
     'BZ1', 'active_buzzer_5v', 'Active HIGH'),
)
SIGNALS = {
    'water sensor': r's to nano (a[0-3]|a[67]), \+ to 5v, and - to gnd\.',
    'lcd': r'sda to nano (a4), scl to nano (a5), vcc to 5v, and gnd to gnd\.',
    'red led': r'nano (d[2-9]|d1[0-2]) > 220 ohm resistor > led anode\. connect the cathode to gnd\.',
    'green led': r'nano (d[2-9]|d1[0-2]) > 220 ohm resistor > led anode\. connect the cathode to gnd\.',
    'buzzer module': r'sig to nano (d[2-9]|d1[0-2]), vcc to 5v, and gnd to gnd\.',
}
BEHAVIOR = re.compile(
    r'the nano is powered by usb\. all modules share the nano.s ground\.\s+'
    r'when water is detected, the lcd should display "([^"\n]{1,32})", the red led should turn on, '
    r'the green led should turn off, and the buzzer should sound\. '
    r'when the sensor is dry, the lcd should display "([^"\n]{1,32})", '
    r'the green led should turn on, and the red led and buzzer should turn off\.', re.I,
)
LAYOUT = {
    'label every connected pin, both resistor values, and each led’s polarity',
    'label every connected pin, both resistor values, and each led\'s polarity',
    'use 5v and gnd net labels to reduce wire crossings',
    'show junction dots only where wires are electrically connected',
    'draw the sensor, lcd, and buzzer as complete modules and keep the schematic to exactly eight components',
}


def parse_nano_water_alarm(prompt):
    if not re.search(r'\barduino nano water detection alarm\b',prompt,re.I):
        return None
    prompt = prompt.replace('×','x').replace('²','2').replace('−','-').replace('Ω','ohm').replace('→','>')
    inventory = re.match(r'\s*(?:(?:generate|draw|create) (?:a clear |a )?schematic for an arduino nano water detection alarm\.\s*)?'
                          r'Use exactly these eight components:\s*(.*?)\s*Wire the components as follows:',
                          prompt,re.I|re.S)
    if not inventory:
        raise ValueError('List the eight Nano alarm components and the wiring for each module and LED.')
    lines = [line.strip().casefold() for line in inventory[1].splitlines() if line.strip()]
    if len(lines)!=len(INVENTORY) or any(
        not re.fullmatch(rf'{index}\.\s+{pattern}',line)
        for index,(line,(pattern,*_)) in enumerate(zip(lines,INVENTORY),1)
    ):
        raise ValueError('Confirm the exact Nano alarm parts, including the 5 V Nano and active-HIGH driver buzzer module.')
    behavior = BEHAVIOR.search(prompt,inventory.end())
    if not behavior:
        raise ValueError('Specify USB power, common ground, and the LCD, LED and buzzer behavior when wet and dry.')
    wires = {}
    for line in prompt[inventory.end():behavior.start()].splitlines():
        if not line.strip():
            continue
        subject,sep,connections = line.strip().removeprefix('-').strip().partition(':')
        subject = subject.casefold()
        match = re.fullmatch(SIGNALS[subject],connections.strip(),re.I) if sep and subject in SIGNALS else None
        if not match or subject in wires:
            raise ValueError(f'Check the Nano alarm wiring for “{subject}”. Give each module or LED one explicit connection line.')
        wires[subject] = tuple(pin.upper() for pin in match.groups())
    if wires.keys()!=SIGNALS.keys():
        raise ValueError('Give the complete water sensor, LCD, both LEDs and buzzer module connections.')
    if len({pin for pins in wires.values() for pin in pins})!=sum(map(len,wires.values())):
        raise ValueError('Use separate Nano pins for the sensor, I2C bus, each LED and the buzzer.')
    instructions = prompt[behavior.end():].strip().casefold()
    if any(clause.strip() not in LAYOUT for clause in instructions.split('.') if clause.strip()):
        raise ValueError('The final drawing instructions contain an unsupported constraint.')
    positions = ((590,215),(210,120),(210,335),(1320,125),(1320,340),(950,125),(950,340),(960,540))
    nets = {
        '5V': ('U1.5V','S1.+','LCD1.VCC','BZ1.VCC'),
        'GND': ('U1.GND','S1.-','LCD1.GND','D1.K','D2.K','BZ1.GND'),
        'WATER_ANALOG': (f'U1.{wires["water sensor"][0]}','S1.S'),
        'SDA': (f'U1.{wires["lcd"][0]}','LCD1.SDA'),
        'SCL': (f'U1.{wires["lcd"][1]}','LCD1.SCL'),
        'RED_DRIVE': (f'U1.{wires["red led"][0]}','R1.1'),
        'RED_ANODE': ('R1.2','D1.A'),
        'GREEN_DRIVE': (f'U1.{wires["green led"][0]}','R2.1'),
        'GREEN_ANODE': ('R2.2','D2.A'),
        'BUZZER_SIG': (f'U1.{wires["buzzer module"][0]}','BZ1.SIG'),
    }
    return Design(
        title='Arduino Nano water detection alarm',
        components=[dict(ref=ref,part=part,value=value,position=dict(x=x,y=y))
                    for (_,ref,part,value),(x,y) in zip(INVENTORY,positions)],
        nets=[dict(name=name,pins=pins,label_only=True if name in {'5V','GND'} else None)
              for name,pins in nets.items()],
        notes=[
            f'Wet: display “{behavior[1]}”, red LED on, green LED off, buzzer on.',
            f'Dry: display “{behavior[2]}”, green LED on, red LED and buzzer off.',
            'Firmware controls both states. Calibrate the wet/dry threshold and verify the I2C address.',
            'USB powers the Nano. Verify that the modules fit the available 5 V current and that their marked pinouts and voltage match. Verify I2C pull-ups on the backpack.',
            'Only connected Nano headers are drawn. LED A is the anode and K is the cathode.',
        ],
    )

"""Small, auditable sources for synthetic schematic tasks. Split before paraphrasing."""
from app.design import Design
from app.design_examples import EXAMPLES
from app.nano_modules import parse_nano_modules
from app.prompt_synthesis import recipe_design
from app.switched_loads import parse_switched_loads
from training.prompt_scale.train import material
from app.prompt_synthesis import read_inventory

# First families train. The last two are withheld for validation and test respectively.
PLAN = {
    'basic': (8000, 'fused_led led_bank rc_ladder'),
    'arduino': (12000, 'uno_heat nano_distance button_low pot_read'),
    'esp32_iot': (10000, 'esp_light esp_thermistor esp_pot esp_button'),
    'sensors': (12000, 'nano_water uno_light nano_sound uno_soil'),
    'analog': (8000, 'rc_low rc_high comparator ne555_astable'),
    'digital': (8000, 'nand_gate schmitt_inverter xor_gate'),
    'power': (8000, 'bridge_rectifier protected_dc regulator'),
    'motors_robotics': (6000, 'fused_motor mega_ldr_servo temperature_motor'),
    'communication': (5000, 'nano_bus controller_lcd at89c51_lcd'),
    'industrial_appliance': (5000, 'fan_panel interlock pilot_panel'),
    'household': (5000, 'room_lights room_vent split_lights'),
    'conversational': (8000, 'uno_noise nano_temp uno_distance nano_soil'),
    'fault_correction': (5000, 'rlc_low rl_high rl_low'),
}
MODULES = {
    'uno_heat': ('temperature','LM35DZ','KS0061, button on D{b}, KS0349 active buzzer on D{d}'),
    'nano_distance': ('distance','HC-SR04','KS0061, KS0349 analog rotation on A{a}, button on D{b}'),
    'nano_water': ('water level','KS0048','KS0061, KS0349 active buzzer on D{d}, button on D{b}'),
    'uno_light': ('light','KS0349 photocell','KS0061, LM35DT on A{c}, button on D{b}'),
    'nano_sound': ('noise','KS0349 analog sound','KS0061, KS0349 soil moisture on A{c}, button on D{b}'),
    'uno_soil': ('soil moisture','KS0349 soil moisture','KS0061, LM35DZ on A{c}, KS0349 active buzzer on D{d}'),
    'nano_bus': ('temperature','LM35DT','KS0061, KS0349 photocell on A{c}, KS0349 analog rotation on A{e}'),
    'uno_noise': ('noise','KS0349 analog sound','KS0061, KS0349 active buzzer on D{d}, KS0349 photocell on A{c}'),
    'nano_temp': ('temperature','KS0349 analog temperature','KS0061, button on D{b}, KS0048 on A{c}'),
    'uno_distance': ('distance','HC-SR04','KS0061, KS0349 soil moisture on A{a}, KS0349 active buzzer on D{b}'),
    'nano_soil': ('soil moisture','KS0349 soil moisture','KS0061, KS0349 analog rotation on A{c}, LM35DT on A{e}'),
}


def station(key,i):
    topic, primary, extra = MODULES[key]
    # A4/A5 belong to the display. Vary inputs without reusing an ADC pin.
    pool = [0,1,2,3] if key.startswith('uno') else [0,1,2,3,6,7]
    a = pool.pop(i%len(pool))
    c = pool.pop((i//6)%len(pool))
    e = pool[(i//30)%len(pool)]
    b = 2+(i//6)%10
    d = 2+(b-2+1+(i//60)%9)%10
    sensor = (f'{primary} TRIG D{d} ECHO D12' if primary=='HC-SR04'
              else f'{primary} on A{a}')
    board = 'Arduino Nano' if key.startswith('nano') else 'Arduino Uno R3'
    items = [board,sensor,*extra.format(a=a,b=b,c=c,d=d,e=e).split(', ')]
    return topic,items


def graph(parts,nets):
    return Design(components=[dict(ref=r,part=p,value=v[0] if v else '')
                              for r,p,*v in (entry.split(':') for entry in parts.split('|'))],
                  nets=[dict(name=f'N{i}',pins=p.split()) for i,p in enumerate(nets.split('|'))],
                  notes=['Isolated low-voltage concept only. Check ratings, polarity and protection.'])


def esp(key,i):
    # ESP32-DevKitC V4 over USB. The input-only ADC pins have external bias.
    r = [4700,6800,8200,10000,12000,15000,18000,22000][i%8]
    parts = f'U1:esp32_devkitc_v4|R1:resistor:{r} ohm|D1:led:Red|R2:resistor:{680+i//8%8*100} ohm'
    adc = 'U1.J2_'+str(3+i//64%4)
    out = 'U1.J2_'+str(9+i//256%3)
    if key=='esp_pot':
        parts += '|RV1:potentiometer:10 kohm'
        nets = f'U1.J2_1 RV1.1|RV1.W R1.1|R1.2 {adc}|U1.J2_14 RV1.2 D1.K'
    elif key=='esp_button':
        parts += '|SW1:pushbutton'
        nets = f'U1.J2_1 R1.1|R1.2 SW1.1 {adc}|U1.J2_14 SW1.2 D1.K'
    else:
        parts += '|S1:'+('ldr' if key=='esp_light' else 'thermistor')
        nets = f'U1.J2_1 S1.1|S1.2 R1.1 {adc}|U1.J2_14 R1.2 D1.K'
    return graph(parts,nets+f'|{out} R2.1|R2.2 D1.A')


def source(key,i):
    if key in MODULES:
        return parse_nano_modules(', '.join(station(key,i)[1]),infer=False)
    if key.startswith('esp_'):
        return esp(key,i)
    if key in EXAMPLES or key=='xor_gate':
        design = EXAMPLES['nand_gate' if key=='xor_gate' else key]()
        if key=='xor_gate':
            next(c for c in design.components if c.ref=='U1').part = 'sn74hc86n'
        return design
    v = [5,6,9,12][i%4]
    if key in ('fan_panel','room_lights','room_vent'):
        n = 3+i//4%6
        loads = {'fan_panel':f'{n} fans','room_lights':f'{n} lamps',
                 'room_vent':f'{n-1} lamps and one fan'}[key]
        return parse_switched_loads(f'one switch and {loads} using {v} V DC')
    supply = f'V1:dc_source:{v} V|'
    if key=='split_lights':
        return graph(supply+'S1:switch|S2:switch|L1:lamp_bulb|L2:lamp_bulb',
                     'V1.+ S1.1 S2.1|S1.2 L1.1|S2.2 L2.1|V1.- L1.2 L2.2')
    if key=='pilot_panel':
        return graph(supply+'S1:switch|F1:fuse:100 mA|L1:lamp_bulb|J1:connector2',
                     'V1.+ F1.1|F1.2 S1.1|S1.2 L1.1 J1.1|V1.- L1.2 J1.2')
    if key=='interlock':
        return graph(supply+'S1:switch|SW1:pushbutton|L1:lamp_bulb|F1:fuse:100 mA',
                     'V1.+ F1.1|F1.2 S1.1|S1.2 SW1.1|SW1.2 L1.1|V1.- L1.2')
    if key=='protected_dc':
        return graph(supply+'F1:fuse:100 mA|D1:diode|C1:capacitor:100 nF|J1:connector2',
                     'V1.+ F1.1|F1.2 D1.A|D1.K J1.1 C1.1|V1.- J1.2 C1.2')
    if key=='regulator':
        return graph('V1:dc_source:5 V|U1:lm1117t_33|C1:capacitor_polarized:10 uF|C2:capacitor_polarized:10 uF|J1:connector2',
                     'V1.+ U1.3 C1.+|U1.2 C2.+ J1.1|V1.- C1.- C2.- J1.2 U1.1')
    items = material(key,i%10,False)
    design = recipe_design(key,read_inventory(', '.join(items.values())))
    # Cross passive values independently rather than coupling each R to one C.
    for part in design.components:
        if part.part=='resistor':
            part.value = f'{1000+100*(i//10%90)} ohm'
        if part.part=='capacitor' and key=='rlc_low':
            part.value = f'{10+10*(i//100%10)} nF'
    return design

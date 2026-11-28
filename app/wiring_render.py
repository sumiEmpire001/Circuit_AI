"""Render grouped module wiring with explicit terminal and cross-sheet net labels."""
from collections import defaultdict
from html import escape

from app.controller_parts import HEADER_J2, HEADER_J3

RAIL_NAMES = {'P3V3':'3V3','EXT5V':'+5V EXT','GND':'GND','SERVO_V':'SERVO V+','BUZ_V':'BUZZER V+',
              'I2C_SDA_5V':'SDA 5V','I2C_SCL_5V':'SCL 5V'}


def net_label(name):
    return RAIL_NAMES.get(name,name)


def terminal_label(component, spec, pin):
    label = spec.get('pin_labels',{}).get(pin)
    if component.part=='esp32_devkitc_v4':
        return label
    if component.part=='sg90_external':
        return {'SIG':'SIG / orange','VCC':'V+ / red','GND':'GND / brown-black'}[pin]
    if component.part=='lamp_bulb':
        return {'1':'+','2':'−'}[pin]
    return f'{label} ({pin})' if label else pin


def connection_table(design):
    parts = {c.ref:c for c in design.components}
    catalog = design.catalog()
    rows = []
    for net in design.nets:
        endpoints = []
        for terminal in net.pins:
            ref,pin = terminal.split('.')
            c = parts[ref]
            spec = catalog[c.part]
            endpoints.append(f'{ref} {terminal_label(c,spec,pin)}')
        rows.append(dict(net=net_label(net.name),terminals=endpoints))
    return rows


class Sheet:
    def __init__(self, design):
        self.elements = []
        self.catalog = design.catalog()
        self.connected = {p:n.name for n in design.nets for p in n.pins}
        self.boxes = {}

    def text(self,x,y,label,style='',anchor='start'):
        self.elements.append(f'<text x="{x}" y="{y}" class="{style}" text-anchor="{anchor}">{escape(label)}</text>')

    def path(self,d,style='wire'):
        self.elements.append(f'<path d="{d}" class="{style}"/>')

    def rect(self,x,y,w,h,style):
        self.elements.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="7" class="{style}"/>')

    def mark(self,c,pin,x,y,net=None,junction=False):
        terminal = f'{c.ref}.{pin}'
        if net:
            self.elements.append(f'<circle cx="{x}" cy="{y}" r="{4 if junction else 2}" fill="#136451" data-pin="{terminal}" data-net="{net}"/>')
        else:
            self.path(f'M {x-4} {y-4} l 8 8 m -8 0 l 8 -8','open')
            self.elements.append(f'<circle cx="{x}" cy="{y}" r="2" fill="none" data-no-connect="{terminal}"/>')

    def port(self,c,pin,x,y,direction,inside,show_net=True):
        spec = self.catalog[c.part]
        net = self.connected.get(f'{c.ref}.{pin}')
        end = x+direction*25
        self.path(f'M {x} {y} H {end}','wire optional' if c.part=='hw484_optional' else 'wire')
        self.mark(c,pin,end,y,net)
        if inside:
            self.text(x-direction*7,y+4,terminal_label(c,spec,pin),'pin','end' if direction>0 else 'start')
        if show_net and net:
            self.text(end+direction*5,y+4,net_label(net),'net','start' if direction>0 else 'end')
        return end

    def board(self,c,x,y):
        w,h = 260,575
        self.boxes[c.ref]=(x,y,w,h)
        self.rect(x,y,w,h,'board')
        self.text(x+w/2,y+27,f'{c.ref} · ESP32 DevKitC V4','board-title','middle')
        self.text(x+w/2,y+47,'ESP32-WROOM-32','board-sub','middle')
        self.text(x+20,y+75,'J2','board-sub')
        self.text(x+w-20,y+75,'J3','board-sub','end')
        for index in range(1,len(HEADER_J2)+1):
            py = y+97+(index-1)*24
            self.port(c,f'J2_{index}',x,py,-1,True)
            self.port(c,f'J3_{index}',x+w,py,1,True)
        self.text(x+w/2,y+h-27,'USB · power input','board-sub','middle')

    def symbol(self,c,x,y,show_pins=True):
        spec = self.catalog[c.part]
        w = 156
        pins = list(spec['pins'])
        height = max(47,25+len(pins)*22)
        self.boxes[c.ref]=(x,y,w,height)
        title= {'isolated_battery':'Low-voltage battery','rated_supply':'Rated DC supply'}.get(c.part,spec['name'])
        self.text(x,y-8,f'{c.ref} · {title}','part')
        if c.part=='nmos':
            self.mosfet(c,x,y)
            return
        if len(pins)==2 and spec['symbol'] in {'resistor','source','lamp','diode','buzzer'}:
            self.passive(c,x,y,pins)
            return
        self.rect(x,y,w,height,'module')
        if c.value:
            self.text(x+7,y+height-5,c.value,'small')
        for index,pin in enumerate(pins):
            self.port(c,pin,x+w,y+17+index*22,1,True,show_pins)
    def mosfet(self,c,x,y):
        g, d, source = y+48,y+20,y+76
        left,right=x+2,x+155
        self.path(f'M {left} {g} H {x+66} M {x+66} {g-16} V {g+16}')
        self.path(f'M {x+76} {g-16} v 8 m 0 4 v 8 m 0 4 v 8 M {x+76} {g-13} H {x+108} V {d} H {right} M {x+76} {g+13} H {x+108} V {source} H {right}','symbol')
        self.path(f'M {x+108} {g} H {x+79} l 8 -4 m -8 4 l 8 4','symbol')
        for pin,px,py,align in [('G',left,g,'start'),('D',right,d,'end'),('S',right,source,'end')]:
            net=self.connected.get(f'{c.ref}.{pin}')
            self.mark(c,pin,px,py,net)
            self.text(px,py-6,pin,'pin',align)
            if net:
                self.text(px,py+15,net_label(net),'net',align)
        self.text(x+78,y+105,c.value,'small','middle')

    def passive(self,c,x,y,pins):
        spec = self.catalog[c.part]
        cy = y+24
        net_a = self.connected.get(f'{c.ref}.{pins[0]}')
        net_b = self.connected.get(f'{c.ref}.{pins[1]}')
        self.path(f'M {x+2} {cy} H {x+45} M {x+104} {cy} H {x+156}')
        if spec['symbol']=='resistor':
            self.elements.append(f'<rect x="{x+45}" y="{cy-10}" width="59" height="20" class="symbol"/>')
        elif spec['symbol']=='diode':
            self.path(f'M {x+45} {cy} H {x+55} V {cy-12} L {x+89} {cy} L {x+55} {cy+12} V {cy} M {x+89} {cy-12} V {cy+12} M {x+89} {cy} H {x+104}','symbol')
        elif c.part=='isolated_battery':
            self.path(f'M {x+45} {cy} H {x+67} M {x+67} {cy-14} V {cy+14} M {x+79} {cy-8} V {cy+8} M {x+79} {cy} H {x+104}','symbol')
        else:
            self.elements.append(f'<circle cx="{x+74}" cy="{cy}" r="17" class="symbol"/>')
            self.path(f'M {x+45} {cy} H {x+57} M {x+91} {cy} H {x+104}','symbol')
            if spec['symbol']=='lamp':
                self.path(f'M {x+64} {cy-10} l 20 20 m -20 0 l 20 -20','symbol')
            elif spec['symbol']=='source':
                self.text(x+74,cy+4,'DC','small','middle')
            else:
                self.text(x+74,cy+4,'BZ','small','middle')
        for pin,px,net,align in [(pins[0],x+2,net_a,'start'),(pins[1],x+156,net_b,'end')]:
            self.mark(c,pin,px,cy,net)
            self.text(px,cy-7,terminal_label(c,spec,pin),'pin',align)
            if net:
                self.text(px,cy+17,net_label(net),'net',align)
        self.text(x+78,cy+33,c.value,'small','middle')

    def divider(self,group,x,y):
        sensor,top,bottom = group
        spec = self.catalog[sensor.part]
        raw_pin = 'ECHO' if 'ECHO' in spec['pins'] else 'AO'
        self.boxes[sensor.ref]=(x,y,148,115)
        self.text(x,y-8,f'{sensor.ref} · {spec["name"]}','part')
        self.rect(x,y,148,113,'module')
        self.port(sensor,'VCC',x+148,y+19,1,True)
        self.port(sensor,'GND',x+148,y+41,1,True)
        aux = 'TRIG' if raw_pin=='ECHO' else 'DO'
        self.port(sensor,aux,x+148,y+63,1,True)
        source_y = y+88
        endpoint = self.port(sensor,raw_pin,x+148,source_y,1,True,False)
        start, stop, dot = x+211,x+288,x+325
        self.path(f'M {endpoint} {source_y} H {start} M {stop} {source_y} H {x+405}')
        self.elements.append(f'<rect x="{start}" y="{source_y-10}" width="{stop-start}" height="20" class="symbol"/>')
        self.boxes[top.ref]=(start,source_y-10,stop-start,20)
        self.text((start+stop)/2,source_y-17,f'{top.ref} · {top.value.replace("kohm","kΩ")}','small','middle')
        raw_net = self.connected[f'{sensor.ref}.{raw_pin}']
        divided = self.connected[f'{top.ref}.2']
        self.mark(top,'1',start,source_y,raw_net)
        self.mark(top,'2',stop,source_y,divided)
        self.text(start-3,source_y+14,'1','pin')
        self.text(stop+3,source_y+14,'2','pin')
        self.mark(bottom,'1',dot,source_y,divided,True)
        self.text(x+413,source_y+4,divided,'net')
        self.path(f'M {dot} {source_y} V {source_y+22} M {dot} {source_y+55} V {source_y+70}')
        self.elements.append(f'<rect x="{dot-9}" y="{source_y+22}" width="18" height="33" class="symbol"/>')
        self.boxes[bottom.ref]=(dot-9,source_y+22,18,33)
        self.mark(bottom,'2',dot,source_y+70,'GND')
        self.text(dot-14,source_y+19,'1','pin')
        self.text(dot-14,source_y+63,'2','pin')
        self.text(dot+15,source_y+42,f'{bottom.ref} · {bottom.value.replace("kohm","kΩ")}','small')
        self.text(dot+8,source_y+75,'GND','net')


def divider_matches(sheet, items):
    sensor,upper,lower=items
    if sensor.part not in {'hc_sr04','mq6_module'} or upper.part!=lower.part or upper.part!='resistor':
        return False
    net = sheet.connected
    raw = 'ECHO' if sensor.part=='hc_sr04' else 'AO'
    signal = net.get(f'{upper.ref}.2')
    return (bool(net.get(f'{sensor.ref}.{raw}')) and net.get(f'{sensor.ref}.{raw}')==net.get(f'{upper.ref}.1')
            and bool(signal) and signal==net.get(f'{lower.ref}.1') and net.get(f'{lower.ref}.2')=='GND')


def render_wiring(design):
    parts = defaultdict(list)
    for c in design.components:
        parts[c.section or 'Other'].append(c)
    sheet = Sheet(design)
    width = 1600
    board = next((c for c in parts.get('Controller',[]) if c.part=='esp32_devkitc_v4'),None)
    if board is None:
        raise ValueError('The wiring presentation requires an ESP32 DevKitC in the Controller section.')
    parts['Controller'].remove(board)
    sheet.board(board,146,108)
    def render_group(group,items,x,y):
        is_divider = len(items)==3 and divider_matches(sheet,items)
        rows = [items[i:i+2] for i in range(0,len(items),2)]
        sizes = [max(77,max(len(sheet.catalog[c.part]['pins']) for c in row)*22+54) for row in rows]
        h = 222 if is_divider else 54+sum(sizes)
        sheet.rect(x,y,497,h,'panel')
        sheet.text(x+19,y+24,group,'section')
        if is_divider:
            sheet.divider(items,x+19,y+48)
        else:
            py = y+52
            for row,size in zip(rows,sizes):
                for i,c in enumerate(row):
                    sheet.symbol(c,x+19+i*246,py)
                py+=size
        return h

    lcd = parts.pop('I²C LCD',[])
    left_bottom = 711+render_group('I²C LCD',lcd,35,711) if lcd else 711
    grid_y = [104,104]
    for group, items in parts.items():
        if not items:
            continue
        index = min(range(2),key=grid_y.__getitem__)
        x,y = 555+index*519,grid_y[index]
        grid_y[index]+=render_group(group,items,x,y)+18
    height = max(*grid_y,left_bottom)+20
    header = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="wiring-title">
    <style>
    text{{font:13px DejaVu Sans,sans-serif;fill:#172b37}} .header{{font-size:25px;font-weight:bold}} .section{{font-size:17px;font-weight:bold}} .part{{font-weight:bold;font-size:11px}}
    .pin{{font-size:10px}} .net{{font-size:10px;font-weight:bold;fill:#136451}} .small{{font-size:10px}}
    .panel{{fill:#fff;stroke:#d1dce5}} .module{{fill:#edf4f8;stroke:#5d798d}} .board{{fill:#e3eff6;stroke:#31586f;stroke-width:2}}
    .board-title{{font-size:17px;font-weight:bold}} .board-sub{{font-size:12px;font-weight:bold}}
    .wire,.symbol,.open{{fill:none;stroke:#136451;stroke-width:1.5}} .symbol{{stroke:#253d4d}} .open{{stroke:#8a4d38}} .optional{{stroke-dasharray:3 2}}
    </style>
    <rect width="100%" height="100%" fill="#f4f7fa"/>
    <title id="wiring-title">{escape(design.title)}</title>'''
    sheet.text(36,42,design.title,'header')
    sheet.text(36,69,'Matching labels identify one electrical net. × marks an open pin. Dashed leads belong to the optional module.')
    sheet.text(36,91,'External +5 V stays off the DevKit 5V header. Relay contacts use an isolated low-voltage lamp loop.')
    return header+'\n'+'\n'.join(sheet.elements)+'</svg>',sheet.boxes,(width,height)

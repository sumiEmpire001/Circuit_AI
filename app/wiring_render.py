"""Render grouped module wiring with explicit terminal and cross-sheet net labels."""
from collections import defaultdict
from html import escape

from app.controller_parts import HEADER_J2, HEADER_J3
from app.route_search import route_orthogonal
from app.module_art import artwork

RAIL_NAMES = {'P3V3':'3V3','EXT5V':'+5V EXT','GND':'GND','SERVO_V':'SERVO V+','BUZ_V':'BUZZER V+',
              'I2C_SDA_5V':'SDA 5V','I2C_SCL_5V':'SCL 5V'}


def net_label(name):
    return RAIL_NAMES.get(name,name)


def terminal_label(component, spec, pin):
    label = spec.get('pin_labels',{}).get(pin)
    if component.part=='arduino_nano_classic':
        function = f' {label}' if label and label!=pin else ''
        return f"{pin}{function} (header {spec['header_numbers'][pin]})"
    if component.part=='uno_r3_usb':
        return pin+(' '+label if label and label!=pin else '')
    if component.part=='led':
        return {'A':'A (anode)','K':'K (cathode)'}[pin]
    if component.part=='esp32_devkitc_v4':
        return label
    if component.part=='sg90_external':
        return {'SIG':'SIG / orange','VCC':'V+ / red','GND':'GND / brown-black'}[pin]
    if component.part=='lamp_bulb':
        return {'1':'+','2':'−'}[pin]
    return f'{label} ({pin})' if label and label!=pin else pin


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
            if not design.presentation and c.part=='hc_sr04':
                endpoints.append(f"{ref} {pin} (position {spec['connector_positions'][pin]})")
            elif not design.presentation and c.part in {'lamp_bulb','sg90_external'}:
                endpoints.append(f'{ref} {pin}')
            else:
                endpoints.append(f'{ref} {terminal_label(c,spec,pin)}')
        rows.append(dict(net=net_label(net.name) if design.presentation=='wiring' else net.name,terminals=endpoints))
    return rows


class Sheet:
    def __init__(self, design):
        self.elements = []
        self.catalog = design.catalog()
        self.connected = {p:n.name for n in design.nets for p in n.pins}
        self.boxes = {}
        self.points = {}
        self.stubs = []
        self.captions = []
        self.nets = design.nets
        self.pending_names = []
        self.terminal_pins = set()

    def text(self,x,y,label,style='',anchor='start'):
        if style in {'part','small','pin'} and label:
            self.captions.append(self.text_box(x,y,label,anchor))
        self.elements.append(f'<text x="{x}" y="{y}" class="{style}" text-anchor="{anchor}">{escape(label)}</text>')

    @staticmethod
    def text_box(x,y,label,anchor):
        width=6.5*len(label)
        left=x-width if anchor=='end' else x-width/2 if anchor=='middle' else x
        return left-1,y-10,left+width+1,y+2

    def path(self,d,style='wire'):
        self.elements.append(f'<path d="{d}" class="{style}"/>')

    def rect(self,x,y,w,h,style):
        self.elements.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="7" class="{style}"/>')

    def mark(self,c,pin,x,y,net=None,side='right'):
        terminal = f'{c.ref}.{pin}'
        self.points[terminal]=(x,y,side)
        if net:
            self.elements.append(f'<circle cx="{x}" cy="{y}" r="1.8" fill="none" data-pin="{terminal}" data-net="{net}"/>')
        else:
            self.path(f'M {x-4} {y-4} l 8 8 m -8 0 l 8 -8','open')
            self.elements.append(f'<circle cx="{x}" cy="{y}" r="2" fill="none" data-no-connect="{terminal}"/>')

    def wire(self,net,x,y,end_x,end_y):
        command = f'H {end_x}' if y==end_y else f'V {end_y}'
        self.elements.append(f'<path d="M {x} {y} {command}" class="wire" data-route-net="{net}"/>')

    def named(self,net,x,y,offset=8,anchor='start'):
        self.elements.append(
            f'<circle cx="{x}" cy="{y}" r="3.4" class="terminal" data-terminal-net="{net}"/>'
            f'<text x="{x+offset}" y="{y+4}" class="net" text-anchor="{anchor}" data-label-net="{net}">{escape(net_label(net))}</text>'
        )

    def port(self,c,pin,x,y,direction,inside,show_net=True):
        spec = self.catalog[c.part]
        net = self.connected.get(f'{c.ref}.{pin}')
        end = x+direction*25
        self.path(f'M {x} {y} H {end}','wire optional' if c.part=='hw484_optional' else 'wire')
        self.stubs.append((min(x,end)+1,y-1,max(x,end)-1,y+1))
        self.mark(c,pin,end,y,net,'right' if direction>0 else 'left')
        if inside:
            self.text(x-direction*7,y+4,terminal_label(c,spec,pin),'pin','end' if direction>0 else 'start')
        if show_net and net:
            self.pending_names.append((f'{c.ref}.{pin}',net,end,y,direction*8,'start' if direction>0 else 'end'))
        return end

    def route_group(self,items,bounds):
        refs = {c.ref for c in items}
        points = {p:point for p,point in self.points.items() if p.split('.')[0] in refs}
        named = {pin for pin, *_ in self.pending_names if pin in points}
        local_routes = {}
        for net in self.nets:
            pins = [pin for pin in net.pins if pin in points]
            if len(pins) < 2:
                continue
            if len(pins) == len(net.pins):
                local_routes[net.name] = (net, None)
            elif all(pin in named for pin in pins):
                # A local wire island must retain one cross-sheet terminal.
                anchor = max(pins, key=lambda pin: points[pin][0])
                local_routes[net.name] = (net.model_copy(update={'pins':pins}), anchor)
        if not local_routes:
            return

        obstacles = [(x+4,y-6,x+w-3,y+h+2) for ref,(x,y,w,h) in self.boxes.items() if ref in refs]
        complete = {name:item for name,item in local_routes.items() if item[1] is None}

        def attempt(candidates, allow_crossings=False):
            removed = {pin for net,anchor in candidates.values() for pin in net.pins if pin != anchor}
            captions = [self.text_box(x+offset,y+4,net_label(net),align)
                        for pin,net,x,y,offset,align in self.pending_names if pin in points and pin not in removed]
            boxes = [r for r in [*self.stubs,*self.captions,*captions]
                     if bounds[0]<=r[0]<=bounds[2] and bounds[1]<=r[1]<=bounds[3]]
            return route_orthogonal(points,[net for net,_ in candidates.values()],
                                    obstacles+boxes,bounds,allow_crossings=allow_crossings) or {}

        result = {}
        if local_routes.keys() != complete.keys():
            # Keep a local shared route only when the whole panel can route without crossings.
            # Otherwise restoring omitted labels could put text over other wires.
            partial = attempt(local_routes)
            if partial.keys() == local_routes.keys():
                result = partial
        if not result and complete:
            result = attempt(complete)
            if len(result) < len(complete):
                result = max(result, attempt(complete, allow_crossings=True), key=len)
        for name,wires in result.items():
            net,anchor = local_routes[name]
            self.elements.extend(wires)
            self.terminal_pins.update(pin for pin in net.pins if pin != anchor)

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
        self.elements.append(artwork(c.part,x-22,y+4,w,.86))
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
            self.mark(c,pin,px,py,net,'left' if pin=='G' else 'right')
            self.text(px,py-6,pin,'pin',align)
            if net:
                self.pending_names.append((f'{c.ref}.{pin}',net,px,py,(-8 if pin=='G' else 8),('end' if pin=='G' else 'start')))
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
            side = 'left' if pin==pins[0] else 'right'
            self.mark(c,pin,px,cy,net,side)
            self.text(px,cy-7,terminal_label(c,spec,pin),'pin',align)
            if net:
                self.pending_names.append((f'{c.ref}.{pin}',net,px,cy,-8 if side=='left' else 8,'end' if side=='left' else 'start'))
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

        self.elements.append(f'<rect x="{start}" y="{source_y-10}" width="{stop-start}" height="20" class="symbol"/>')
        self.boxes[top.ref]=(start,source_y-10,stop-start,20)
        self.text((start+stop)/2,source_y-17,f'{top.ref} · {top.value.replace("kohm","kΩ")}','small','middle')
        raw_net = self.connected[f'{sensor.ref}.{raw_pin}']
        divided = self.connected[f'{top.ref}.2']
        self.wire(raw_net,endpoint,source_y,start,source_y)
        self.wire(divided,stop,source_y,dot,source_y)
        self.wire(divided,dot,source_y,x+405,source_y)
        self.wire(divided,dot,source_y,dot,source_y+22)
        self.mark(top,'1',start,source_y,raw_net,'left')
        self.mark(top,'2',stop,source_y,divided)
        self.text(start-3,source_y+14,'1','pin')
        self.text(stop+3,source_y+14,'2','pin')
        self.mark(bottom,'1',dot,source_y+22,divided,'top')
        self.elements.append(f'<circle cx="{dot}" cy="{source_y}" r="3.5" fill="#136451" data-junction-net="{divided}"/>')
        self.named(divided,x+405,source_y)
        self.wire('GND',dot,source_y+55,dot,source_y+70)
        self.elements.append(f'<rect x="{dot-9}" y="{source_y+22}" width="18" height="33" class="symbol"/>')
        self.boxes[bottom.ref]=(dot-9,source_y+22,18,33)
        self.mark(bottom,'2',dot,source_y+55,'GND','bottom')
        self.named('GND',dot,source_y+70)
        self.text(dot-14,source_y+19,'1','pin')
        self.text(dot-14,source_y+63,'2','pin')
        self.text(dot+15,source_y+42,f'{bottom.ref} · {bottom.value.replace("kohm","kΩ")}','small')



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
        sizes = [max(77,max(len(sheet.catalog[c.part]['pins']) for c in row)*22+67) for row in rows]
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
        if not is_divider:
            sheet.route_group(items,(x+3,y+29,x+494,y+h-4))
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
    for pin,net,x,y,offset,anchor in sheet.pending_names:
        if pin not in sheet.terminal_pins:
            sheet.named(net,x,y,offset,anchor)
    height = max(*grid_y,left_bottom)+20
    header = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="wiring-title" data-crossing-style="junction-dot">
    <style>
    text{{font:13px DejaVu Sans,sans-serif;fill:#172b37}} .header{{font-size:25px;font-weight:bold}} .section{{font-size:17px;font-weight:bold}} .part{{font-weight:bold;font-size:11px}}
    .pin{{font-size:10px}} .net{{font-size:10px;font-weight:bold;fill:#136451}} .small{{font-size:10px}}
    .panel{{fill:#fff;stroke:#d1dce5}} .module{{fill:#edf4f8;stroke:#5d798d}} .board{{fill:#e3eff6;stroke:#31586f;stroke-width:2}}
    .board-title{{font-size:17px;font-weight:bold}} .board-sub{{font-size:12px;font-weight:bold}}
    .terminal{{fill:#fff;stroke:#136451;stroke-width:1.5}}
    .wire,.symbol,.open{{fill:none;stroke:#136451;stroke-width:1.5}} .symbol{{stroke:#253d4d}} .open{{stroke:#8a4d38}} .optional{{stroke-dasharray:3 2}}
    </style>
    <rect width="100%" height="100%" fill="#f4f7fa"/>
    <title id="wiring-title">{escape(design.title)}</title>'''
    sheet.text(36,42,design.title,'header')
    sheet.text(36,69,'Solid wires join pins and junctions. A named terminal (○) joins the same name across groups. × marks an open pin.')
    sheet.text(36,91,'External +5 V stays off the DevKit 5V header. Relay contacts use an isolated low-voltage lamp loop.')
    return header+'\n'+'\n'.join(sheet.elements)+'</svg>',sheet.boxes,(width,height)

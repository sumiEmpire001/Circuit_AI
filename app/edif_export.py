"""EDIF 2 0 0 interchange for verified grouped wiring schematics.

The OrCAD-shaped schematic export is experimental until tested in Proteus.
No Proteus project bytes or vendor libraries are generated here.
"""
from collections import defaultdict
from unicodedata import normalize
from xml.etree import ElementTree as ET

from app.wiring_audit import spans
from app.wiring_render import terminal_label

SCALE = 100
DIRECTIONS = {'input':'INPUT','output':'OUTPUT','power_in':'INPUT','power_out':'OUTPUT'}


def quoted(value):
    value = value.translate(str.maketrans({'Ω':'ohm','²':'2','×':'x','−':'-','·':'-','–':'-','—':'-'}))
    value = normalize('NFKD',value).encode('ascii','ignore').decode('ascii')
    return '"'+''.join(f'%{ord(c)}%' if c in {'"', '%'} else c if c.isprintable() else ' ' for c in value)+'"'


def point(x,y):
    return f'(pt {round(x*SCALE)} {round(-y*SCALE)})'


def path(*points):
    return '(path (pointList '+' '.join(point(*p) for p in points)+'))'


def rectangle(x,y,w,h):
    return f'(rectangle {point(x,y)} {point(x+w,y+h)})'


def display(group,x,y,justify='UPPERLEFT'):
    return f'(display {group} (justify {justify}) (origin {point(x,y)}))'


def property_string(name,value,where=''):
    text = f'(stringDisplay {quoted(value)} {where})' if where else quoted(value)
    key = name.upper().replace(' ','_32_')
    return f'(property (rename {key} {quoted(name)}) (string {text}))'


def pin_edge(kind, location, w):
    x,y = location
    if kind in {'resistor','diode','lamp','source','buzzer','nmos'}:
        return x,y
    return (0,y) if x<0 else (w,y)


def symbol_art(kind, positions, w,h, part):
    if kind=='resistor':
        a,b=positions.values()
        if a[0]==b[0]:
            x=a[0]
            return [rectangle(x-9,min(a[1],b[1]),18,abs(a[1]-b[1]))]
        x=min(a[0],b[0])
        length=abs(a[0]-b[0])
        y=a[1]
        inset=40 if length>110 else 0
        art=[rectangle(x+inset,y-10,length-2*inset,20)]
        if inset:
            art.extend((path((x,y),(x+inset,y)),path((x+length-inset,y),(x+length,y))))
        return art
    if kind in {'diode','source','lamp','buzzer'}:
        a,b=positions.values()
        x=(a[0]+b[0])/2
        y=a[1]
        radius=17
        art=[path(a,(x-radius,y)),path((x+radius,y),b)]
        if kind=='diode':
            art.extend((path((x-radius,y-12),(x+radius,y),(x-radius,y+12),(x-radius,y-12)),
                        path((x+radius,y-12),(x+radius,y+12))))
        elif part=='isolated_battery':
            art.extend((path((x-17,y),(x-6,y)),path((x+6,y),(x+17,y)),
                        path((x-6,y-15),(x-6,y+15)),path((x+6,y-8),(x+6,y+8))))
        else:
            art.append(f'(circle {point(x-radius,y)} {point(x+radius,y)})')
            if kind=='lamp':
                art.extend((path((x-10,y-10),(x+10,y+10)),path((x-10,y+10),(x+10,y-10))))
        return art
    if kind=='nmos':
        g,d,s=(positions[pin] for pin in ('G','D','S'))
        y=g[1]
        return [path(g,(66,y)),path((66,y-16),(66,y+16)),
                path((76,y-16),(76,y-8)),path((76,y-4),(76,y+4)),path((76,y+8),(76,y+16)),
                path(d,(108,d[1]),(108,y-13),(76,y-13)),
                path(s,(108,s[1]),(108,y+13),(76,y+13)),
                path((108,y),(79,y),(87,y-4)),path((79,y),(87,y+4))]
    return [rectangle(0,0,w,h)]


def part_cell(index,component,spec,box,points):
    x,y,w,h=box
    positions={pin:(points[f'{component.ref}.{pin}'][0]-x,points[f'{component.ref}.{pin}'][1]-y)
               for pin in spec['pins']}
    pin_ids={pin:f'P{idx}' for idx,pin in enumerate(spec['pins'],1)}
    ports=[]
    implementations=[]
    kind=spec['symbol']
    glyphs=symbol_art(kind,positions,w,h,component.part)
    for pin,role in spec['pins'].items():
        key=pin_ids[pin]
        name=terminal_label(component,spec,pin)
        px,py=positions[pin]
        edge=pin_edge(kind,(px,py),w)
        justify,tx = ('CENTERRIGHT',edge[0]-6) if px>w/2 else ('CENTERLEFT',edge[0]+6)
        show = kind not in {'resistor','diode','lamp','source','buzzer','nmos'}
        pin_name = display('PINNAME',tx,py,justify) if show else ''
        ports.append(f'(port (rename {key} {quoted(name)}) (direction {DIRECTIONS.get(role,"INOUT")}) (designator {quoted(pin)}))')
        wire = f'(figure PIN {path((px,py),edge)})' if (px,py)!=edge else ''
        implementations.append(f'(portImplementation (name {key} {pin_name}) (connectLocation (figure PORT (dot {point(px,py)}))) {wire})')
    cell=f'(cell (rename C{index} {quoted(component.ref+" "+spec["name"])}) (cellType GENERIC) (view NORMAL (viewType SCHEMATIC) (interface {" ".join(ports)} (symbol (boundingBox {rectangle(0,0,w,h)}) (figure BODY {" ".join(glyphs)}) {" ".join(implementations)}))))'
    return cell,pin_ids


def export_edif(design,svg,boxes,size):
    root=ET.fromstring(svg)
    points,wires,labels,dots={},defaultdict(list),defaultdict(list),defaultdict(list)
    for node in root.iter():
        if (terminal:=node.get('data-pin') or node.get('data-no-connect')):
            points[terminal]=(float(node.get('cx')),float(node.get('cy')))
        if net:=node.get('data-route-net'):
            wires[net].extend(spans(node.get('d','')))
        if net:=node.get('data-terminal-net'):
            labels[net].append((float(node.get('cx')),float(node.get('cy'))))
        if net:=node.get('data-junction-net'):
            dots[net].append((float(node.get('cx')),float(node.get('cy'))))
    # Give direct logical terminals a short wire, like an OrCAD off-board connection.
    for net in design.nets:
        pin_by_location={points[pin]:pin for pin in net.pins}
        for index,(x,y) in enumerate(labels[net.name]):
            terminal=pin_by_location.get((x,y))
            if terminal is None:
                continue
            bx,_,width,_=boxes[terminal.split('.')[0]]
            end=x+(-9 if x<bx+width/2 else 9)
            wires[net.name].append((x,y,end,y))
            labels[net.name][index]=(end,y)
    instances, cells, pin_ids, ref_ids = [],[],{},{}
    connected={pin:net.name for net in design.nets for pin in net.pins}
    catalog=design.catalog()
    for number,component in enumerate(design.components,1):
        spec=catalog[component.part]
        x,y,_,_=boxes[component.ref]
        cell,ports=part_cell(number,component,spec,boxes[component.ref],points)
        cells.append(cell)
        instance_id=f'I{number}'
        ref_ids[component.ref]=instance_id
        designation=f'(designator (stringDisplay {quoted(component.ref)} {display("PARTREFERENCE",x,y-12)}))'
        value=property_string('Value',component.value,display('PARTVALUE',x,y-1)) if component.value else ''
        pin_states=[]
        for p,key in ports.items():
            terminal=f'{component.ref}.{p}'
            pin_ids[terminal]=key
            is_open=property_string('Is No Connect','False' if terminal in connected else 'True')
            pin_states.append(f'(portInstance {key} (designator {quoted(p)}) {is_open})')
        instances.append(f'(instance (rename {instance_id} {quoted(component.ref)}) (viewRef NORMAL (cellRef C{number} (libraryRef MASTER))) (transform (origin {point(x,y)})) {designation} {value} {" ".join(pin_states)})')
    nets,ports,terminals=[],[],[]
    for i,net in enumerate(design.nets,1):
        key=f'N{i}'
        label=net.name
        refs=[f'(portRef {pin_ids[pin]} (instanceRef {ref_ids[pin.split(".")[0]]}))' for pin in net.pins]
        if anchors:=labels[label]:
            refs.append(f'(portRef {key})')
            ports.append(f'(port (rename {key} {quoted(label)}) (direction INOUT))')
            for x,y in anchors:
                terminals.append(f'(portImplementation (name {key} {display("PORT",x+6,y-3)}) (connectLocation (figure PORT (dot {point(x,y)}))))')
        paths=[path((a,b),(c,d)) for a,b,c,d in wires[label]]
        wire=f'(figure WIRE {" ".join(paths)})' if paths else ''
        junctions=' '.join('(dot '+point(*at)+')' for at in dots[label])
        junctions=f'(figure WIRE {junctions})' if junctions else ''
        nets.append(f'(net (rename {key} {quoted(label)}) (joined {" ".join(refs)}) {wire} {junctions})')
    technology='(technology (numberDefinition (scale 1 (e 254 -7) (unit DISTANCE))) ' \
        +' '.join(f'(figureGroup {group} (pathWidth 12) (textHeight 900))'
                  for group in ('BODY','PORT','PIN','WIRE','PINNAME','PARTREFERENCE','PARTVALUE'))+')'
    page=f'(page MAIN (pageSize {rectangle(0,0,*size)})\n'+'\n'.join([*instances,*nets,*terminals])+')'
    top=f'(cell TOP (cellType GENERIC) (view SCHEMATIC (viewType SCHEMATIC) (interface {" ".join(ports)}) (contents {page})))'
    return '\n'.join([
        '(edif CircuitAI (edifVersion 2 0 0) (edifLevel 0) (keywordMap (keywordLevel 0))',
        f'(library MASTER (edifLevel 0) {technology}',*cells,top,')',
        f'(design (rename CircuitAI {quoted(design.title)}) (cellRef TOP (libraryRef MASTER)))',')','',
    ])

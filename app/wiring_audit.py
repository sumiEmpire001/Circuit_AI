"""Verify wire geometry and the electrical joins made by named SVG terminals."""
from collections import defaultdict
import re
from xml.etree import ElementTree as ET

from app.route_guard import audit_routes
from app.wiring_render import net_label

COMMAND = re.compile(r'\b([MHV])\s+(-?\d+(?:\.\d+)?)(?:\s+(-?\d+(?:\.\d+)?))?')


def spans(code):
    point = None
    for op,x,y in COMMAND.findall(code):
        x = float(x)
        if op=='M':
            point = (x,float(y))
            continue
        following = (x,point[1]) if op=='H' else (point[0],x)
        if following!=point:
            yield (*map(min,zip(point,following)),*map(max,zip(point,following)))
        point = following


def touches(a,b):
    return max(a[0],b[0])<=min(a[2],b[2]) and max(a[1],b[1])<=min(a[3],b[3])


def point(node):
    return float(node.get('cx')),float(node.get('cy'))


def islands(wires):
    remaining=set(range(len(wires)))
    while remaining:
        seed=remaining.pop()
        visited={seed}
        stack=[seed]
        while stack:
            index=stack.pop()
            joined={other for other in remaining if touches(wires[index],wires[other])}
            remaining-=joined
            visited|=joined
            stack.extend(joined)
        yield visited


def verify_wiring(svg,expected):
    geometry=audit_routes(svg)
    wires,pins,labels,dots=defaultdict(list),defaultdict(list),defaultdict(list),defaultdict(set)
    root=ET.fromstring(svg)
    opens={}
    visible_names=defaultdict(list)
    for node in root.iter():
        if net:=node.get('data-route-net'):
            wires[net].extend(spans(node.get('d','')))
        if pin:=node.get('data-pin'):
            pins[node.get('data-net')].append((pin,point(node)))
        if net:=node.get('data-terminal-net'):
            labels[net].append(point(node))
        if net:=node.get('data-junction-net'):
            dots[net].add(point(node))
        if net:=node.get('data-label-net'):
            visible_names[net].append(node.text)
        if pin:=node.get('data-no-connect'):
            opens[pin]=point(node)
    issues=defaultdict(set)
    bodies=[]
    for node in root.iter():
        if node.tag.endswith('rect') and node.get('class') in {'module','board'}:
            x,y,w,h=(float(node.get(key)) for key in ('x','y','width','height'))
            bodies.append((x+1,y+1,x+w-1,y+h-1))
    open_points=list(opens.values())
    all_nets=set(wires)|set(pins)|set(labels)|set(dots)|set(expected)|set(visible_names)
    owners=defaultdict(set)
    for net in all_nets:
        for at in [p for _,p in pins[net]]+labels[net]:
            owners[at].add(net)
    for net in all_nets:
        terminals=pins[net]
        names={name for name,_ in terminals}
        if net not in expected or names!=set(expected[net]) or len(names)!=len(terminals):
            issues[net].add('incorrect terminal membership')
        segments=wires[net]
        named=set(labels[net])
        if visible_names[net]!=[net_label(net)]*len(labels[net]):
            issues[net].add('incorrect visible terminal name')
        if any(len(owners[at])>1 or at in open_points for at in named|{p for _,p in terminals}):
            issues[net].add('coincident terminals on different nets')
        for other in all_nets-{net}:
            foreign=[p for _,p in pins[other]]+labels[other]
            if any(touches(w,p+p) for w in segments for p in foreign):
                issues[net].add('wire touches a foreign terminal')
        if any(touches(w,p+p) for w in segments for p in open_points):
            issues[net].add('wire touches an open pin')
        if any(touches(w,b) for w in segments for b in bodies):
            issues[net].add('wire through a symbol body')
        for p in {p for w in segments for p in (w[:2],w[2:])}|dots[net]:
            directions=set()
            for a,b,c,d in segments:
                if touches((a,b,c,d),p+p):
                    directions.update(key for key,active in
                                      (('left',a<p[0]),('right',c>p[0]),('up',b<p[1]),('down',d>p[1])) if active)
            if (len(directions)>=3)!=(p in dots[net]):
                issues[net].add('incorrect junction dot')
        pin_points={p for _,p in terminals}
        groups=[]
        for group in islands(segments):
            on_wire={p for p in named|pin_points if any(touches(segments[i],p+p) for i in group)}
            groups.append(on_wire)
        covered=set().union(*groups)
        groups.extend({p} for p in (pin_points|named)-covered)
        if len(groups)>1 and any(not (group & named) for group in groups):
            issues[net].add('disconnected copper without named terminal')
        if any(not (group & pin_points) for group in groups):
            issues[net].add('orphan wire or named terminal')
        if any(p in opens for p in names):
            issues[net].add('connected pin marked open')
    conflict_nets={n for conflict in geometry['conflicts'] for n in conflict['nets']}
    for net in conflict_nets:
        issues[net].add('unintended cross-net contact')
    continuous=set(geometry['continuous_nets'])
    verified=set(expected)-set(issues)
    geometry.update(passed=not issues, verified_nets=sorted(verified),
                    terminal_connected_nets=sorted(verified-continuous),
                    named_only_nets=geometry['label_only_nets'],
                    interrupted_nets=[item for item in geometry['interrupted_nets']
                                      if item['net'] not in verified],
                    wiring_failures={name:sorted(errors) for name,errors in sorted(issues.items())},
                    junction_dots=sum(len(locations) for locations in dots.values()))
    return geometry

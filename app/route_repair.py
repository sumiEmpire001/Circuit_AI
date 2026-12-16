"""Try alternative net orders and remove conflicting visible routes, not electrical nets."""
from html import unescape
import re
from collections import Counter
from app.multi_render import filter_port_placement, layout, render_design
from app.route_guard import audit_routes
from app.route_search import route_grid, route_parallel_led, route_channels

def route_names(svg):
    return {unescape(n) for n in re.findall(r'data-route-net="([^"]+)"',svg)}

def remove_routes(svg,names):
    return re.sub(r'<(?:path|circle)\b[^>]*\bdata-(?:route|junction)-net="([^"]+)"[^>]*/>',lambda m:'' if unescape(m[1]) in names else m[0],svg)

NET_LABEL = re.compile(r'<text\b[^>]*data-label-net="([^"]+)"[^>]*>[^<]*</text>')
LABEL_POSITION = re.compile(r'\bx="(-?[0-9.]+)" y="(-?[0-9.]+)"[^>]*text-anchor="(start|middle|end)"')


def compact_net_labels(svg, continuous, prefer_end=False):
    """Keep one label per continuous net and prefer readable terminal positions."""
    complete=set(continuous)
    candidates={}
    used=[]
    for match in NET_LABEL.finditer(svg):
        name=unescape(match[1])
        position=LABEL_POSITION.search(match[0])
        box=None
        if position:
            x,y=float(position[1]),float(position[2])
            anchor=position[3]
            width=len(name)*7 + 4
            left=x-width if anchor=='end' else x-width/2 if anchor=='middle' else x
            box=(left,y-12,left+width,y+3)
        if name in complete:
            candidates.setdefault(name,[]).append((match.start(),box))
        elif box is not None:
            used.append(box)
    selected=set()
    for choices in sorted(candidates.values(),key=len):
        def collisions(candidate):
            _,bounds=candidate
            if bounds is None:
                return 0
            left,top,right,bottom=bounds
            return sum(left<r and right>l and top<b and bottom>t for l,t,r,b in used)
        # Channel routes turn near the left endpoint. Prefer the longer
        # straight approach from the right for their single signal label.
        if prefer_end:
            choices.sort(key=lambda c: 'text-anchor="end"' not in svg[c[0]:svg.find('>',c[0])])
        offset,box=min(choices,key=collisions)
        selected.add(offset)
        if box is not None:
            used.append(box)
    return NET_LABEL.sub(
        lambda match: match[0] if unescape(match[1]) not in complete or match.start() in selected else '',
        svg,
    )


AUDIT_SCOPE = ('Cross-net overlaps, endpoint contacts, junctions and visible pin-to-pin continuity. '
               'Undotted interior crossings are separate nets.')

def route_score(svg,size,audit,removed=0,initial=0):
    return (len(audit['continuous_nets']),len(route_names(svg)),-removed,-initial,
            -audit['undotted_crossings'],-audit['wire_length_svg_units'],-size[0]*size[1])


def render_repaired(design,validation):
    nets=[net for net in design.nets if not net.label_only]
    orders=[nets,list(reversed(nets)),sorted(nets,key=lambda n:(-len(n.pins),n.name)),sorted(nets,key=lambda n:(len(n.pins),n.name))]
    if sum(len(n.pins) for n in nets)>150: orders=orders[:1]
    best=None
    seen=set()
    attempts=0
    channels = len(nets)!=len(design.nets)
    repeated = route_channels(design,validation) if channels else route_parallel_led(design,validation)
    if repeated is not None:
        svg,boxes,size=repeated
        audit=audit_routes(svg)
        attempts+=1
        if audit['passed'] and not audit['undotted_crossings'] and len(audit['continuous_nets'])==len(nets):
            audit.update(attempts=attempts,removed_routes=[],initial_conflicts=0,scope=AUDIT_SCOPE)
            return compact_net_labels(svg,audit['continuous_nets'],prefer_end=channels),boxes,size,audit
    net_by_pin={pin:net for net in nets for pin in net.pins}
    compact_filter=bool(filter_port_placement(design,net_by_pin))
    if compact_filter:
        candidate=route_grid(design,validation,allow_crossings=True,compact_spacing=True)
        if candidate:
            svg,boxes,size=candidate
            audit=audit_routes(svg)
            attempts+=1
            if audit['passed'] and len(audit['continuous_nets'])==len(nets):
                best=(route_score(svg,size,audit),svg,boxes,size,audit,[],0)
    grid=route_grid(design,validation)
    if grid is not None:
        for allow_crossings,rails_first in ((False,False),(True,False),(True,True)):
            if compact_filter and attempts>=3 and (best is None or best[0][0]<len(nets)):
                break
            svg,boxes,size=route_grid(design,validation,allow_crossings=True,rails_first=rails_first) if allow_crossings else grid
            audit=audit_routes(svg)
            attempts+=1
            if audit['passed']:
                score=route_score(svg,size,audit)
                if best is None or score>best[0]:
                    best=(score,svg,boxes,size,audit,[],0)
            if best is not None and best[0][0]==len(nets) and best[4]['undotted_crossings']==0:
                break
    for order in orders[:1] if grid is not None else orders:
        if best is not None and best[0][0]==len(nets) and best[0][1]==len(nets): break
        key=tuple(n.name for n in order)
        if key in seen: continue
        seen.add(key)
        attempts+=1
        svg,boxes,size=render_design(design,validation,route_order=order)
        audit=audit_routes(svg)
        initial=len(audit['conflicts'])
        removed=set()
        while audit['conflicts']:
            counts=Counter(n for conflict in audit['conflicts'] for n in conflict['nets'])
            victim=max(counts,key=lambda n:(counts[n],n))
            removed.add(victim)
            svg=remove_routes(svg,{victim})
            audit=audit_routes(svg)
        coverage=len(route_names(svg))
        score=route_score(svg,size,audit,len(removed),initial)
        if best is None or score>best[0]:
            best=(score,svg,boxes,size,audit,sorted(removed),initial)
        if coverage==len(nets) and len(audit['continuous_nets'])==len(nets): break
    if (not compact_filter and grid is not None and 5<=len(design.components)<=12
            and not any(c.position for c in design.components)
            and layout(design,True)[0]!=best[2]):
        crossing_modes = (True,False) if best[4]['undotted_crossings'] else (False,True)
        for crossings in crossing_modes:
            if attempts>=4:
                break
            candidate=route_grid(design,validation,allow_crossings=crossings,compact_spacing=True)
            if candidate is None:
                break
            svg,boxes,size=candidate
            audit=audit_routes(svg)
            attempts+=1
            if audit['passed']:
                score=route_score(svg,size,audit)
                if score>best[0]:
                    best=(score,svg,boxes,size,audit,[],0)
                if len(audit['continuous_nets'])==len(nets) and audit['undotted_crossings']==0:
                    break
    _,svg,boxes,size,audit,removed,initial=best
    audit.update(attempts=attempts,removed_routes=removed,initial_conflicts=initial,scope=AUDIT_SCOPE)
    return compact_net_labels(svg,audit['continuous_nets']),boxes,size,audit

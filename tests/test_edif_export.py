"""Round-trip the EDIF using an independent S-expression parser."""
from pathlib import Path

import sexpdata
from fastapi.testclient import TestClient

from app.main import app

PROMPT=Path(__file__).with_name('fixtures').joinpath('esp32_wiring.txt').read_text()


def children(node,tag):
    return [item for item in node if isinstance(item,list) and str(item[0]).casefold()==tag]


def one(node,tag):
    (found,)=children(node,tag)
    return found


def key(item):
    return str(item[1] if isinstance(item,list) else item)


def test_edif_round_trip_preserves_pin_assignments_and_geometry():
    browser=TestClient(app)
    draft=browser.post('/v2/draft',json={'prompt':PROMPT}).json()
    resp=browser.post('/v2/export/edif',json=draft['design'])
    assert resp.status_code==200
    assert resp.headers['content-type']=='application/x-edif'
    assert resp.headers['content-disposition'].endswith('.edf"')
    root=sexpdata.loads(resp.text)
    assert one(root,'edifversion')[1:]==[2,0,0]
    lib=one(root,'library')
    cells={key(cell[1]):cell for cell in children(lib,'cell')}
    top=one(one(cells['TOP'],'view'),'contents')
    page=one(top,'page')
    port_maps={}
    pin_locations={}
    for inst in children(page,'instance'):
        name=key(inst[1])
        ref=one(one(inst,'designator'),'stringdisplay')[1]
        cell=key(one(one(inst,'viewref'),'cellref')[1])
        interface=one(one(cells[cell],'view'),'interface')
        port_maps[name]=(ref,{key(p[1]):one(p,'designator')[1] for p in children(interface,'port')})
        xy=one(one(one(inst,'transform'),'origin'),'pt')[1:]
        for pin in children(one(interface,'symbol'),'portimplementation'):
            where=one(one(one(pin,'connectlocation'),'figure'),'dot')
            position=one(where,'pt')[1:]
            pin_locations[name,key(one(pin,'name')[1])]=tuple(x+y for x,y in zip(xy,position))
    expected={n['name']:set(n['pins']) for n in draft['design']['nets']}
    observed={}
    junctions=0
    for n in children(page,'net'):
        result=set()
        vertices=[]
        drawn=set()
        for group in children(n,'figure'):
            for wire in children(group,'path'):
                points=[tuple(p[1:]) for p in children(one(wire,'pointlist'),'pt')]
                assert len(points)==2
                assert points[0]!=points[1]
                assert points[0][0]==points[1][0] or points[0][1]==points[1][1]
                drawn.update(points)
            junctions+=len(children(group,'dot'))
        for p in children(one(n,'joined'),'portref'):
            r=children(p,'instanceref')
            if r:
                name=key(r[0][1])
                ref,ports=port_maps[name]
                result.add(f'{ref}.{ports[key(p[1])]}')
                vertices.append(pin_locations[name,key(p[1])])
        assert set(vertices)<=drawn
        observed[n[1][2]]=result
    assert len(port_maps)==30
    assert observed==expected
    assert junctions==6
    assert any(p[0]=='A1' and 'J2_3' in p[1].values() for p in port_maps.values())


def test_edif_rejects_non_wiring_designs():
    client=TestClient(app)
    draft=client.post('/v2/draft',json={'prompt':'5v led with 330 ohm resistor'}).json()
    assert client.post('/v2/export/edif',json=draft['design']).status_code==422

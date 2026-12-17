from collections import Counter
import json
from pathlib import Path
from random import Random
import pytest

from app.circuitlm import draft_local
from app.design import check_design, Position
from app.multi_render import parallel_return_placement
from app.route_repair import render_repaired
from training.section5.corpus import sample,PLAN
from training.section5.evaluate import score

ROOT = Path(__file__).resolve().parents[1]/'training'
CASES = [row for name in ('brief_wires3','parts_first6')
         for row in json.loads((ROOT/'benchmarks'/f'{name}.json').read_text())['cases']]


@pytest.mark.parametrize('case',CASES,ids=lambda row:row['id'])
def test_direct_briefs(case):
    assert score(dict(case,expected='wire',nets=case['nets'].values()))[0]=='exact'


@pytest.mark.parametrize('index',[1,2])
def test_parallel_returns_follow_nets(index):
    design = draft_local(CASES[index]['prompt'])
    design.components.reverse()
    design.nets.reverse()
    pins = {p:n for n in design.nets for p in n.pins}
    assert len(parallel_return_placement(design,pins))==5
    *_,audit = render_repaired(design,check_design(design))
    assert audit['passed'] and not audit['undotted_crossings']
    assert len(audit['continuous_nets'])==4
    design.components[0].position = Position(x=950,y=750)
    assert not parallel_return_placement(design,pins)


@pytest.mark.parametrize('old,new',[
    ('V2 5 V','V2 230 V'), ('D1.A','D1.UNKNOWN'),('F3 125 mA fuse','F3 125 mA fuse and a motor'),
    ('R5 560 ohm','R5 0 ohm'),('F3 125','V2 125'),('D1.K','D1.A'),
    ('Restore R5.2 to D1.A','Do not restore R5.2 to D1.A'),
    ('F3.1','V2.-'),('amber LED','unknown part'),
])
def test_no_partial_wiring(old,new):
    assert old in CASES[0]['prompt']
    with pytest.raises(ValueError):
        draft_local(CASES[0]['prompt'].replace(old,new))


def test_counts_and_family_partitions():
    m = json.loads((ROOT/'section5'/'manifest.json').read_text())
    assert m['splits']=={'train':80000,'validation':10000,'test':10000}
    assert m['categories']=={name:row[0] for name,row in PLAN.items()}
    assert Counter(m['families'].values())==dict(train=18,validation=13,test=13)
    for category,(_,keys) in PLAN.items():
        for key in keys.split():
            row = sample(key,7,Random(45),category)
            assert len(row['components'])>=5
            assert score(row)[0]=='exact'

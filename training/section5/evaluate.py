"""Score frozen JSONL against the local draft path, separating clarification from wrong graphs."""
import sys
import gzip
import lzma
import json
from collections import Counter, defaultdict
from pathlib import Path
from app.circuitlm import draft_local
from app.brief_reader import role
from app.design import check_design


def score(row):
    try:
        design = draft_local(row['prompt'])
    except ValueError as error:
        return 'clarify',str(error)
    if check_design(design)['errors']:
        return 'erc_error',''
    if {c.ref:[c.part,c.value] for c in design.components} != row['components']:
        return 'parts',str([(c.ref,c.part,c.value) for c in design.components])
    if sorted(sorted(n.pins) for n in design.nets)!=sorted(sorted(g) for g in row['nets']):
        return 'wiring',str([n.pins for n in design.nets])
    if row['expected']=='restore' and not any(s.startswith('Restored') for s in design.notes):
        return 'missed_repair',''
    return 'exact',''


def evaluate(path,split):
    stats = defaultdict(Counter)
    failures = set()
    import hashlib
    digest = hashlib.sha256()
    reader = lzma.open if Path(path).suffix=='.xz' else gzip.open
    with reader(path,'rb') as stream:
        for line in stream:
            digest.update(line)
            row = json.loads(line)
            if row['split']!=split:
                continue
            key = row['family']
            clauses = row['prompt'][:-1].split('. ')
            stats[key]['roles']+=len(clauses)
            stats[key]['correct_roles']+=sum(role(c)==r for c,r in zip(clauses,row['roles'],strict=True))
            outcome,detail = score(row)
            stats[key][outcome]+=1
            if outcome!='exact' and (key,outcome) not in failures:
                print(key,outcome,detail[:140],row['prompt'][:170],flush=True)
                failures.add((key,outcome))
    manifest = json.loads(Path(__file__).with_name('manifest.json').read_text())
    if digest.hexdigest()!=manifest['sha256'] or not stats:
        raise ValueError('Unexpected data file or split')
    total = sum(stats.values(),Counter())
    print(split,total)
    Path(__file__).with_name(split+'.json').write_text(json.dumps(dict(total=total,families=stats),indent=2)+'\n')


if __name__=='__main__':
    evaluate(*sys.argv[1:])

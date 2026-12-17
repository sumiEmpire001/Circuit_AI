"""Compare name-free requests to independent project circuit expectations."""
import json
from pathlib import Path
from app.circuitlm import draft_local

root = Path(__file__).resolve().parent
cases = json.loads((root.parent/'benchmarks/github_projects.json').read_text())['cases']
topics = json.loads((root/'unseen.json').read_text())


def evaluate(descriptions=topics):
    scores = {}
    for name,description in descriptions.items():
        for board,alias in [('uno','Arduino Uno R3'),('esp','ESP32 DevKitC V4')]:
            key = name+'_'+board
            expected = next(c for c in cases if c['id']==key)
            try:
                design = draft_local(description+' on '+alias+'.')
            except ValueError:
                scores[key]='clarification'
                continue
            matches = (design.title.lower().startswith(name.replace('-',' ')) and
                       {c.ref:[c.part,c.value] for c in design.components}==expected['components'] and
                       sorted(sorted(n.pins) for n in design.nets)==sorted(sorted(v) for v in expected['nets'].values()))
            scores[key]='exact' if matches else 'wrong'
    return scores


if __name__=='__main__':
    print(json.dumps(dict(development=evaluate(),holdout=evaluate(
        json.loads((root/'holdout.json').read_text()))),indent=1))

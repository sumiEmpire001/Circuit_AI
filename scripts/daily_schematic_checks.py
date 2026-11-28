"""Check five-component prompts through Studio, including emitted wire geometry."""
import argparse
import json
import os
from pathlib import Path

from playwright.sync_api import sync_playwright
from published_benchmark import submit
from routing_measurement import DOM_SNAPSHOT, measure


def check(page, case):
    expected = case['components']
    if len(expected)!=5 or len({model for model,_ in expected.values()})!=5:
        raise ValueError(f'{case["id"]} must specify five distinct component types.')
    response = submit(page,'auto',case['prompt'])
    result = {'id':case['id'],'kind':case['kind'],'status':response.status,'passed':False}
    data = response.json()
    if not response.ok:
        return result | {'problem':data.get('detail')}
    parts = {c['ref']:[c['part'],c['value']] for c in data['design']['components']}
    required = {frozenset(pins) for pins in case['nets'].values()}
    nets = {n['name']:set(n['pins']) for n in data['design']['nets']}
    if parts!=expected or {frozenset(pins) for pins in nets.values()}!=required:
        return result | {'problem':'component values or pin membership differ','parts':parts,
                         'nets':{name:sorted(pins) for name,pins in nets.items()}}
    image = page.locator('#canvas svg')
    geometry = measure(image.evaluate(DOM_SNAPSHOT),nets)
    errors = data['validation']['errors']
    conflicts = data['routing_audit']['conflicts']
    passed = geometry['strict_passed']==len(nets) and not errors and not conflicts
    return result | {'passed':passed,'nets':len(nets),'geometry':geometry,
                     'electrical_errors':errors,'contacts':conflicts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('fixture',type=Path)
    args = parser.parse_args()
    fixture=json.loads(args.fixture.read_text())
    cases=fixture['cases']
    if not 5<=len(cases)<=10 or len({c['id'] for c in cases})!=len(cases):
        parser.error('Use five to ten uniquely identified circuits.')
    with sync_playwright() as playwright:
        browser=playwright.chromium.launch(executable_path=os.getenv('BROWSER_EXECUTABLE'))
        page=browser.new_page()
        page.goto(os.getenv('STUDIO_TEST_URL','http://127.0.0.1:8765/studio'))
        page.get_by_text('Input options',exact=True).click()
        results=[check(page,c) for c in cases]
        browser.close()
    print(json.dumps({'date':fixture['date'],'passed':sum(r['passed'] for r in results),
                      'total':len(results),'results':results},indent=2))
    return 0 if all(r['passed'] for r in results) else 1


if __name__=='__main__':
    raise SystemExit(main())

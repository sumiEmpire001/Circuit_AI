"""Check five-component prompts through Studio, including emitted wire geometry."""
import argparse
from collections import defaultdict
import hashlib
import json
from math import isclose
import os
from pathlib import Path

from playwright.sync_api import sync_playwright
from published_benchmark import submit
from routing_measurement import DOM_SNAPSHOT, intersection, measure

VISIBLE_PIN_LABELS = r"""svg => Array.from(svg.querySelectorAll('[data-pin-number]'), node => {
    const pin = node.getAttribute('data-pin-number');
    const label = node.parentElement.querySelector(`[data-pin-label="${pin}"]`);
    return [pin, [node.textContent, label?.textContent].filter(Boolean).join(' ').replace(/\s+/g, ' ').trim()];
})"""


def check(page, case, screenshots=None, *, five_distinct=True):
    expected = case['components']
    if five_distinct and (len(expected)!=5 or len({model for model,_ in expected.values()})!=5):
        raise ValueError(f'{case["id"]} must specify five distinct component types.')
    response = submit(page,'auto',case['prompt'])
    result = {'id':case['id'],'kind':case['kind'],'status':response.status,'passed':False}
    data = response.json()
    if not response.ok:
        return result | {'problem':data.get('detail')}
    parts = {c['ref']:[c['part'],c['value']] for c in data['design']['components']}
    required = {name:set(pins) for name,pins in case['nets'].items()}
    nets = {n['name']:set(n['pins']) for n in data['design']['nets']}
    result.update(parts=parts, actual_nets={name:sorted(pins) for name,pins in nets.items()})
    expected_groups = {frozenset(pins) for pins in required.values()}
    actual_groups = {frozenset(pins) for pins in nets.values()}
    if parts!=expected or actual_groups!=expected_groups or len(nets)!=len(required):
        return result | {'problem':'component values or pin membership differ'}
    if case['kind']=='pin prose' and required!=nets:
        return result | {'problem':'explicit net names differ'}

    image = page.locator('#canvas svg')
    snapshot = image.evaluate(DOM_SNAPSHOT)
    geometry = measure(snapshot,nets)
    visible = defaultdict(list)
    for pin,label in image.evaluate(VISIBLE_PIN_LABELS):
        visible[pin].append(label)
    expected_labels = case.get('pin_labels', {})
    label_failures = {pin:{'expected':label,'actual':visible[pin]} for pin,label in expected_labels.items()
                      if visible[pin]!=[label]}
    open_pins = image.locator('[data-open-pin]').evaluate_all(
        'nodes => nodes.map(node => [node.dataset.openPin, Number(node.dataset.x), Number(node.dataset.y)])')
    missing_open_pins = sorted(set(case.get('open_pins', ())) - {pin for pin, _, _ in open_pins})
    open_contacts = sorted({
        (pin, name) for pin, x, y in open_pins for name, a, b, c, d in snapshot['segments']
        if intersection((x,y,x,y), (min(a,c),min(b,d),max(a,c),max(b,d)))
    })
    active_low = image.locator('[data-active-low]').evaluate_all(
        'nodes => nodes.map(node => node.getAttribute("data-active-low"))')
    missing_active_low = sorted(set(case.get('active_low_pins', ())) - set(active_low))
    calculation_failure = None
    if estimate := case.get('calculation'):
        result['calculations'] = data.get('calculations', [])
        matches = [row for row in result['calculations'] if row['kind'] == estimate['kind']]
        field = estimate['field']
        if (len(matches)!=1 or field not in matches[0] or
                not isclose(matches[0][field], estimate['value'], rel_tol=1e-9)):
            calculation_failure = 'incorrect nominal calculation'
        elif estimate['visible'] not in page.locator('#calculations').inner_text():
            calculation_failure = 'nominal calculation is missing from Studio'
        if calculation_failure:
            result['problem'] = calculation_failure
    if screenshots:
        expanded = page.add_style_tag(content='#canvas { height: auto; overflow: visible; }')
        try:
            image.screenshot(path=str(screenshots / f'{case["id"]}.png'))
        finally:
            expanded.evaluate('style => style.remove()')
    errors = data['validation']['errors']
    conflicts = data['routing_audit']['conflicts']
    passed = (geometry['strict_passed']==len(nets) and
              not (errors or conflicts or label_failures or missing_open_pins or open_contacts or
                   missing_active_low or calculation_failure))
    return result | {'passed':passed,'nets':len(nets),'geometry':geometry,
                     'electrical_errors':errors,'contacts':conflicts,'pin_label_failures':label_failures,
                     'missing_open_pins':missing_open_pins,'open_pin_contacts':open_contacts,
                     'missing_active_low_pins':missing_active_low,
                     'visible_pin_labels':{pin:visible[pin] for pin in expected_labels}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('fixture',type=Path)
    parser.add_argument('--screenshots', type=Path)
    args = parser.parse_args()
    fixture_bytes = args.fixture.read_bytes()
    fixture=json.loads(fixture_bytes)
    cases=fixture['cases']
    if not 5<=len(cases)<=10 or len({c['id'] for c in cases})!=len(cases):
        parser.error('Use five to ten uniquely identified circuits.')
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser=playwright.chromium.launch(executable_path=os.getenv('BROWSER_EXECUTABLE'))
        page=browser.new_page()
        page.goto(os.getenv('STUDIO_TEST_URL','http://127.0.0.1:8765/studio'))
        page.get_by_text('Input options',exact=True).click()
        results=[check(page,c,args.screenshots) for c in cases]
        browser.close()
    scores = {kind:{'passed':sum(r['passed'] for r in results if r['kind']==kind),
                    'total':sum(r['kind']==kind for r in results)}
              for kind in dict.fromkeys(r['kind'] for r in results)}
    print(json.dumps({'date':fixture['date'],'fixture_sha256':hashlib.sha256(fixture_bytes).hexdigest(),
                      'passed':sum(r['passed'] for r in results), 'total':len(results),
                      'scores':scores,'results':results},indent=2))
    return 0 if all(r['passed'] for r in results) else 1


if __name__=='__main__':
    raise SystemExit(main())

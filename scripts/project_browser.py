"""Check the generated SVG and pin assignments through Studio's normal Generate button."""
import hashlib
import json
import os
from pathlib import Path
from playwright.sync_api import sync_playwright
from daily_schematic_checks import check

FIXTURE = Path(__file__).resolve().parents[1]/'training/benchmarks/github_projects.json'
ESP = {'J2_1':'J2.1 3V3','J2_5':'J2.5 GPIO34','J2_6':'J2.6 GPIO35',
       'J2_10':'J2.10 GPIO26','J2_11':'J2.11 GPIO27','J2_14':'J2.14 GND',
       'J3_6':'J3.6 GPIO21','J3_8':'J3.8 GPIO19','J3_9':'J3.9 GPIO18','J3_13':'J3.13 GPIO4'}
SONAR = {'VCC':'VCC / 1','TRIG':'TRIG / 2','ECHO':'ECHO / 3','GND':'GND / 4'}


def verify(page,case):
    pins = [p for g in case['nets'].values() for p in g]
    case['pin_labels'] = {p:(SONAR.get(pin,pin) if p.startswith('S1.') else ESP.get(pin,pin)) for p in pins for pin in [p.split('.')[1]]}
    result = check(page,case,five_distinct=case['id'].endswith('_five'))
    if 'geometry' not in result:
        return result
    named = {'GND'}
    if 'power' in case['nets']:
        named.add('P3V3' if '_esp' in case['id'] else '5V')
    geom = result['geometry']
    expected = sorted([name,p] for name in named for p in result['actual_nets'].get(name,[]))
    shown = page.locator('#canvas svg').evaluate("""(svg,names) => [...svg.querySelectorAll('[data-pin]')]
        .filter(p=>names.includes(p.dataset.net)).map(p=>{
          const l=p.previousElementSibling;
          return [l.dataset.labelNet===p.dataset.net && l.getBBox().width>0 &&
            Math.abs(+l.getAttribute('x')-+p.getAttribute('cx'))===5 &&
            Math.abs(+l.getAttribute('y')-+p.getAttribute('cy'))===5 ? l.textContent : 'bad',p.dataset.pin]
        })""",sorted(named))
    result['visible_rails'] = len(shown)
    result['passed'] = (expected==sorted(shown) and geom['strict_failures']=={n:['label only'] for n in named}
                        and geom['strict_passed']==len(case['nets'])-len(named)
                        and not geom['undotted_crossings'] and not geom['overlapping_net_label_pairs']
                        and not any(result[k] for k in ('contacts','electrical_errors','open_pin_contacts',
                                                        'pin_label_failures','missing_open_pins','missing_active_low_pins')))
    return result


if __name__=='__main__':
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('BROWSER_EXECUTABLE'))
        page=browser.new_page()
        page.goto(os.getenv('STUDIO_TEST_URL','http://127.0.0.1:8765/studio'))
        page.get_by_text('Input options',exact=True).click()
        results=[verify(page,c) for c in json.loads(FIXTURE.read_bytes())['cases']]
        browser.close()
    print(json.dumps(dict(fixture_sha256=hashlib.sha256(FIXTURE.read_bytes()).hexdigest(),
                          passed=sum(c['passed'] for c in results),results=results),indent=1))
    raise SystemExit(int(not all(c['passed'] for c in results)))

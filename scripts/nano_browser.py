"""Score prompt ground truth and named rails without changing the strict wire metric."""
from collections import Counter
import argparse
import hashlib
import json
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

from daily_schematic_checks import check

FIXTURE = Path(__file__).resolve().parents[1]/'training/benchmarks/five_part_20261216.json'
NANO = {'GND':'GND / 4','5V':'5V / 27',
        **{f'D{i}':f'D{i} / {i+3}' for i in range(2,13)},
        **{f'A{i}':f'A{i} / {i+19}' for i in range(8)},
        'A4':'A4 SDA / 23','A5':'A5 SCL / 24'}
UNO = {'A4':'A4 SDA','A5':'A5 SCL'}
TO220 = {'1':'1 VS','2':'2 GND','3':'3 VOUT'}
SR04 = {'VCC':'VCC / 1','TRIG':'TRIG / 2','ECHO':'ECHO / 3','GND':'GND / 4'}
TO92 = {'1':'1 VS','2':'2 VOUT','3':'3 GND'}


def run_case(page,case):
    labels = {}
    for group in case['nets'].values():
        for pin in group:
            ref,number = pin.split('.')
            model = case['components'][ref][0]
            labels[pin] = {'arduino_nano_classic':NANO,'uno_r3_usb':UNO,'lm35dz':TO92,
                           'lm35dt':TO220,'hc_sr04':SR04}.get(model,{}).get(number,number)
    result = check(page,dict(case,pin_labels=labels))
    if 'geometry' not in result:
        return result
    svg = page.locator('#canvas svg')
    # Require one adjacent visible power label for every single rail endpoint.
    printed = svg.evaluate("""svg => [...svg.querySelectorAll('[data-pin]')].filter(
        p=>['GND','5V'].includes(p.dataset.net)).map(p=>{
        const label=p.previousElementSibling;
        return [p.dataset.pin,label.dataset.labelNet,label.textContent,
                Math.abs(+label.getAttribute('x')-+p.getAttribute('cx')),
                Math.abs(+label.getAttribute('y')-+p.getAttribute('cy')),label.getBBox().width>0];
    })""")
    expected = Counter((pin,name,name,5,5,True) for name in ['5V','GND']
                       for pin in result['actual_nets'].get(name,[]))
    geometry = result['geometry']
    complete = (Counter(map(tuple,printed))==expected and
                geometry['strict_failures']=={'5V':['label only'],'GND':['label only']} and
                geometry['strict_passed']==len(case['nets'])-2 and
                not geometry['overlapping_net_label_pairs'] and not geometry['undotted_crossings'] and
                not any(result[k] for k in ['contacts','electrical_errors','pin_label_failures',
                                            'open_pin_contacts','missing_open_pins','missing_active_low_pins']))
    return result | {'strict_all_wires':result['passed'],'passed':complete,
                     'visible_power_labels':len(printed)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--wired',action='store_true',help='Require every net to be physically wired')
    parser.add_argument('--fixture',type=Path,default=FIXTURE)
    args = parser.parse_args()
    fixture = args.fixture
    cases = json.loads(fixture.read_bytes())['cases']
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.getenv('BROWSER_EXECUTABLE'))
        page = browser.new_page()
        page.goto(os.getenv('STUDIO_TEST_URL','http://127.0.0.1:8765/studio'))
        page.get_by_text('Input options',exact=True).click()
        results = []
        for case in cases:
            result = check(page,case) if args.wired else run_case(page,case)
            if args.wired and result.get('geometry',{}).get('undotted_crossings'):
                result.update(passed=False,problem='undotted crossing')
            results.append(result)
        browser.close()
    print(json.dumps(dict(fixture_sha256=hashlib.sha256(fixture.read_bytes()).hexdigest(),
                          passed=sum(r['passed'] for r in results),results=results),indent=2))
    return int(not all(r['passed'] for r in results))


if __name__=='__main__':
    raise SystemExit(main())

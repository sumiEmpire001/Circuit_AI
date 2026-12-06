"""Verify the long ESP32 brief's pin groups and named-terminal geometry in Studio."""
from collections import Counter
import json
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

from published_benchmark import submit
from routing_measurement import DOM_SNAPSHOT, intersection, measure

FIXTURES = Path(__file__).resolve().parents[1] / 'tests' / 'fixtures'
PRINTED_NAMES = {
    'P3V3':'3V3', 'EXT5V':'+5V EXT', 'SERVO_V':'SERVO V+', 'BUZ_V':'BUZZER V+',
    'I2C_SDA_5V':'SDA 5V', 'I2C_SCL_5V':'SCL 5V',
}


def bounds(x, y, u, v):
    return min(x, u), min(y, v), max(x, u), max(y, v)


def islands(rectangles):
    remaining = set(range(len(rectangles)))
    while remaining:
        frontier = [remaining.pop()]
        island = set(frontier)
        while frontier:
            rectangle = rectangles[frontier.pop()]
            connected = {i for i in remaining if intersection(rectangle, rectangles[i])}
            remaining -= connected
            island |= connected
            frontier.extend(connected)
        yield {rectangles[i] for i in island}


def check(page):
    expected = {name:set(pins.split()) for name,pins in
                json.loads((FIXTURES/'esp32_wiring_nets.json').read_text()).items()}
    response = submit(page, 'auto', (FIXTURES/'esp32_wiring.txt').read_text())
    assert response.ok, response.text()
    result = response.json()
    assert {net['name']:set(net['pins']) for net in result['design']['nets']} == expected
    assert len(result['connection_table']) == len(expected)
    assert not result['validation']['errors']

    svg = page.locator('#canvas svg')
    snapshot = svg.evaluate(DOM_SNAPSHOT)
    snapshot['bodies'] = svg.locator('rect.board, rect.module').evaluate_all(
        """nodes => nodes.map(node => ['x','y','width','height'].map(attr => Number(node.getAttribute(attr))))""")
    geometry = measure(snapshot, expected)
    continuous = set(expected) - geometry['strict_failures'].keys()
    for name, issues in geometry['strict_failures'].items():
        assert set(issues) <= {'label only', 'interrupted wire'}, (name, issues)

    named_points = svg.locator('[data-terminal-net]').evaluate_all("""nodes => nodes.map(node => [
        node.dataset.terminalNet, Number(node.getAttribute('cx')), Number(node.getAttribute('cy'))
    ])""")
    open_points = svg.locator('[data-no-connect]').evaluate_all("""nodes => nodes.map(node => [
        node.dataset.noConnect, Number(node.getAttribute('cx')), Number(node.getAttribute('cy'))
    ])""")
    visible_names = svg.locator('[data-label-net]').evaluate_all(
        'nodes => nodes.map(node => [node.dataset.labelNet, node.textContent.trim()])')
    assert Counter(map(tuple, visible_names)) == Counter(
        (name, PRINTED_NAMES.get(name, name)) for name, _, _ in named_points)
    assert {name for name, _, _ in named_points} == set(expected) - continuous
    for name in expected:
        pins = {(x,y,x,y) for net, _, x, y in snapshot['pins'] if net == name}
        named = {(x,y,x,y) for net, x, y in named_points if net == name}
        wires = [bounds(x,y,u,v) for net,x,y,u,v in snapshot['segments'] if net == name]
        foreign = [(x,y,x,y) for net,x,y in named_points if net != name]
        foreign.extend((x,y,x,y) for _,x,y in open_points)
        assert not any(intersection(wire, point) for wire in wires for point in foreign), name
        for island in islands(wires + sorted(pins | named)):
            assert island & pins, (name, 'wire island without a pin')
            assert not named or island & named, (name, 'island lacks a named terminal')
    return {
        'components':len(result['design']['components']),
        'nets':len(expected),
        'physical_pin_endpoints':sum(map(len, expected.values())),
        'continuous_nets':len(continuous),
        'named_terminal_nets':len(expected) - len(continuous),
        'printed_named_terminals':len(named_points),
        'undotted_crossings':geometry['undotted_crossings'],
    }



def check_pin_navigation(page):
    page.locator('#netTrace').select_option('GND')
    chooser = page.get_by_label('Go to pin')
    pins = chooser.locator('option').evaluate_all('options => options.map(option => option.value).slice(1)')
    expected = json.loads((FIXTURES/'esp32_wiring_nets.json').read_text())['GND'].split()
    assert pins == expected
    page.get_by_role('button', name='+ Zoom', exact=True).click()
    page.get_by_role('button', name='+ Zoom', exact=True).click()
    visible = page.locator('#canvas').evaluate("""canvas => Array.from(canvas.querySelectorAll('[data-pin].trace-match'))
        .map(pin => {
            const a = canvas.getBoundingClientRect(), b = pin.getBoundingClientRect();
            return [pin.dataset.pin, b.top >= a.top && b.bottom <= a.bottom &&
                                     b.left >= a.left && b.right <= a.right];
        })""")
    hidden = next(pin for pin, visible_in_canvas in visible if not visible_in_canvas)
    chooser.select_option(hidden)
    pin = page.locator('#canvas [data-pin].pin-focus')
    assert pin.get_attribute('data-pin') == hidden
    assert pin.evaluate("""pin => {
        const a = pin.closest('#canvas').getBoundingClientRect(), b = pin.getBoundingClientRect();
        return b.top >= a.top && b.bottom <= a.bottom && b.left >= a.left && b.right <= a.right;
    }""")
    page.locator('#netTrace').select_option('')
    assert chooser.is_hidden() and pin.count() == 0
    page.get_by_role('button', name='Fit', exact=True).click()
    return {'ground_pins_available': len(pins), 'offscreen_pin_reached': hidden}

def main():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.getenv('BROWSER_EXECUTABLE'))
        page = browser.new_page()
        page.goto(os.getenv('STUDIO_TEST_URL', 'http://127.0.0.1:8765/studio'))
        page.get_by_text('Input options', exact=True).click()
        report = check(page)
        report['pin_navigation'] = check_pin_navigation(page)
        print(json.dumps(report, indent=2))
        browser.close()


if __name__ == '__main__':
    main()

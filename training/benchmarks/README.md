# Published topology benchmark

The published-v1 fixture freezes four externally sourced circuit topologies, their adaptations, locally authored prose prompts, and expected netlists. It is excluded from the classifier corpus and reviewed-prompt aliases. It is a small pilot with independent source provenance, rather than a blinded acceptance benchmark prepared by a separate evaluator.

Run `python scripts/published_benchmark.py` with Chromium and a Studio server on port 8765. Use `STUDIO_TEST_URL`, `BROWSER_EXECUTABLE`, and `PUBLISHED_RESULTS_DIR` to override defaults.

Each case is submitted twice through Studio. Local mode must reproduce the declared devices, values, and groups of terminals to count as an exact interpretation. A clarification is reported separately from an incorrect accepted draft. Net names are ignored in this score because the prose does not prescribe them. Built-in mode receives the reference circuit directly. The separate SVG checker verifies expected pins, continuity, contacts, symbol clearance, and junctions. Crossings and wire length are reported separately. Visual metrics use SVG units and do not establish circuit behavior.

The initial comparison on commit `f47f827` produced 0 exact interpretations, four clarifications, and 15 of 15 verified nets when given the reference circuits. The six-net LM358 example had 18 undotted crossings in the initial render. These counts do not establish a general routing accuracy percentage. Preserve published-v1 for regression comparison and add fresh topologies and prompts in a separately versioned fixture.

## Routing stress suite

Run `python -m scripts.routing_stress --cases 5000 --output routing-stress.json` from the repository root. The suite varies component positions within 18 SVG units of the original layout for eight authored example circuits. The scorer reads rendered SVG independently of the router and reports per-example continuity, unintended contacts, and failure reasons. The report includes the seed and case count.

These synthetic variants exercise layout and editing regressions. The independent acceptance benchmark still needs held-out external topologies and separate scoring of prompt interpretation.

To score a frozen external fixture, supply its path with `python scripts/published_benchmark.py --fixture path/to/fixture.json`. The report includes the SHA-256 digest and case-level contact failures so runs can be tied to the same input data. Fixture provenance and independent review must be established separately.

`published_v2.json` adds three separately versioned reference adaptations from TI's LM1117, LM35, and SN74HC00 application figures. The sources supply the topologies. The fixture records local adaptations and uses locally authored prompts. Its cases are outside the training fixtures and can be scored separately from published-v1.

## December 2 five-part Studio batch

The [prompt fixture](five_part_20261202.json) records the expected five catalog parts and exact terminal groups for each circuit. These cases were authored before the baseline run. The candidate was developed against the resulting failures, so this batch measures fixes to exposed cases. The visible pin-label assertions were added to the fixture after the baseline. The [comparison report](five_part_20261202_results.json) records the original clarification messages, generated parts and net groups, visible pin labels, and independent SVG results.

| Check | November 28 checkpoint `a0a8e32` | December 2 candidate |
| --- | ---: | ---: |
| New pin-prose prompts | 0 / 4 | 4 / 4 |
| New functional prompts | 0 / 3 | 3 / 3 |
| New batch continuous nets | 0 / 30 | 30 / 30 |
| November 28 batch | 6 / 6 | 6 / 6 |
| Existing Chromium net checks, 33 cases | 385 / 385 | 385 / 385 |
| ESP32 wiring brief, exact nets / physical endpoints | 30 / 97 | 30 / 97 |
| ESP32 wiring brief, fully continuous / named-terminal nets | 12 / 18 | 12 / 18 |
| 199-component LED bank, continuous nets | 101 / 101 | 101 / 101 |
| Published v1 functional / explicit nets | 0 / 4 and 15 / 15 | 0 / 4 and 15 / 15 |
| Published v2 functional / explicit nets | 3 / 3 and 12 / 12 | 3 / 3 and 12 / 12 |
| Backend pytest | 679 passed | 691 passed |

Chromium submitted the prompts using the normal Generate button. The candidate passed visible pin-label checks on all 46 recorded terminals. The 30 new nets have 33 undotted crossings, zero unintended contacts and zero strict continuity or junction failures. The existing 33-case benchmark retained the same aggregate wire length and crossing count. Grouping the DevKit's J2 and J3 terminals on opposite sides reduced its new five-part case from 8,074 to 6,550 SVG wire units and from six to four crossings, compared with the intermediate parser-only result. The existing grouped ESP32 brief retains exact pin membership with named connections across the sheet. The checks do not establish physical operation or generalize to arbitrary prompts.

The new functional circuits use three local classifier categories and 18 newly authored descriptions. Rebuild the weights with `python training/train.py`. The main intent and module-heading weights reproduce byte-for-byte. Package and topology references include [TI NE555](https://www.ti.com/lit/ds/symlink/ne555.pdf), [TI LM358-N](https://www.ti.com/lit/ds/symlink/lm358-n.pdf), [TI SN74HC14](https://www.ti.com/lit/ds/symlink/sn74hc14.pdf), [TI LM35](https://www.ti.com/lit/ds/symlink/lm35.pdf) and [Espressif DevKitC V4](https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32/esp32-devkitc/user_guide.html). For routing, Wybrow, Marriott and Stuckey's [Orthogonal Connector Routing](https://doi.org/10.1007/978-3-642-11805-0_22) describes object avoidance and route cost. [Adaptagrams libavoid](https://github.com/mjwybrow/adaptagrams/blob/master/cola/libavoid/README) documents its LGPL-2.1 routing implementation. Circuit AI uses its own router.

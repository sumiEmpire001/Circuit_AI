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

## December 3 five-part Studio batch

The [prompt fixture](five_part_20261203.json) records seven new circuits, each with five distinct catalog parts and expected terminal groups. The [comparison report](five_part_20261203_results.json) lists every clarification, generated part and net, and Chromium SVG check. The same fixture was submitted to the previous checkpoint and the candidate. These seven cases measure fixes to observed failures. The published reference fixtures were preserved for regression.

| Check | Previous checkpoint `67c94f9` | December 3 candidate |
| --- | ---: | ---: |
| New pin-prose prompts | 0 / 4 | 4 / 4 |
| New functional prompts | 0 / 3 | 2 / 3 |
| New batch continuous nets | 0 / 35 | 30 / 35 |
| December 2 batch | 7 / 7 | 7 / 7 |
| November 28 batch | 6 / 6 | 6 / 6 |
| Existing Chromium cases | 385 / 385 nets | 387 / 387 nets |
| Backend pytest | 691 passed | 701 passed |
| Seeded placement stress, 256 cases | 1,280 / 1,280 nets | 1,344 / 1,344 nets |
| 199-component LED bank | 101 / 101 nets | 101 / 101 nets |
| 30-component ESP32 brief | 97 endpoints, 12 continuous and 18 named-terminal nets | 97 endpoints, 12 continuous and 18 named-terminal nets |
| Published v1 functional / explicit nets | 0 / 4 and 15 / 15 | 0 / 4 and 15 / 15 |
| Published v2 functional / explicit nets | 3 / 3 and 12 / 12 | 3 / 3 and 12 / 12 |

The two additional regression nets come from resistive biasing for the spare channel in Studio's built-in comparator example. This follows TI's full-differential approach for a 5 V supply. The new test with directly grounded spare comparator inputs remains a miss. Studio explicitly requests separate current-limited biases. [TI comparator application guidelines, §9.1](https://www.ti.com/lit/an/snoaa35f/snoaa35f.pdf)

The six new schematics that passed had 39 checked pin labels, 43 undotted crossings, correct junctions, and zero unintended contacts with either connected or open terminals. The new window comparator used 3,589 SVG wire units and seven crossings with input–IC–output placement, compared with 5,520 units and 15 crossings under default placement. The XOR case used 3,545 SVG wire units compared with 5,310 before placement, with seven crossings in both renders. The long ESP32 uses named terminals for 18 nets and retains one undotted crossing. Physical operation was outside the tests.

The local block classifier adds 16 authored examples across two new categories and uses the requested hardware to constrain intent candidates. Running `python training/train.py` reproduces all weights. The new fixtures use [TI SN74HC86](https://www.ti.com/lit/ds/symlink/sn74hc86.pdf), [TI SN74HC74](https://www.ti.com/lit/ds/symlink/sn74hc74.pdf), [TI TLC555](https://www.ti.com/lit/ds/symlink/tlc555.pdf), [TI LM1117](https://www.ti.com/lit/ds/symlink/lm1117.pdf) and [TI LM393](https://www.ti.com/lit/ds/symlink/lm393.pdf). The placement comparison considers orthogonal route length and crossings alongside exact connectivity, drawing on Wybrow, Marriott and Stuckey's [routing paper](https://doi.org/10.1007/978-3-642-11805-0_22) and the [LGPL-2.1 libavoid reference](https://github.com/mjwybrow/adaptagrams/blob/master/cola/libavoid/README). The implementation uses Circuit AI's own router.

## December 4 five-part Studio batch

The [prompt fixture](five_part_20261204.json) includes six new five-part circuits with independent package and terminal expectations. The [comparison report](five_part_20261204_results.json) records each baseline clarification, actual part list, net membership, and browser geometry result.

| Check | Previous checkpoint `a1ea19c` | December 4 candidate |
| --- | ---: | ---: |
| Explicit pin prose | 0 / 4 | 4 / 4 |
| Functional prompts | 0 / 2 | 2 / 2 |
| Continuous nets in the new batch | 0 / 33 | 33 / 33 |
| Backend tests | 701 passed | 709 passed |
| Existing Studio regressions | 387 / 387 nets | 387 / 387 nets |
| 199-component LED bank | 101 / 101 nets | 101 / 101 nets |
| ESP32 long brief | 97 endpoints, 12 continuous and 18 named-terminal nets | 97 endpoints, 12 continuous and 18 named-terminal nets |
| Published v1 functional / explicit nets | 0 / 4 and 15 / 15 | 0 / 4 and 15 / 15 |
| Published v2 functional / explicit nets | 3 / 3 and 12 / 12 | 3 / 3 and 12 / 12 |

Chromium validated 44 physical and logical labels, six active-low bubbles, 19 explicitly open terminals, all junctions, and zero unintended contacts in the new circuits. The selector and decoder had 26 undotted crossings under the earlier breakout placement and 23 with the adjusted placement. Combined wire length changed from 7,716 to 7,566 SVG units. The earlier five-part batches scored 6 / 6 on November 28, 7 / 7 on December 2, and 6 / 7 on December 3, including the same documented comparator clarification.

Run `python scripts/esp32_browser_benchmark.py` alongside the existing Studio suite. It uses the preserved physical pin expectations from the backend regression fixture and inspects continuous and named-terminal connections in the browser. It now runs in the browser workflow.

The classifier adds 12 locally authored descriptions and two synthesis categories. `python training/train.py` reproduces all model weights. Sources include [TI SN74HC157](https://www.ti.com/lit/ds/symlink/sn74hc157.pdf), [TI SN74HC138](https://www.ti.com/lit/ds/symlink/sn74hc138.pdf), [TI SN74HC165](https://www.ti.com/lit/ds/symlink/sn74hc165.pdf), [TI LM311](https://www.ti.com/lit/ds/symlink/lm311.pdf), [TI SN74HC164](https://www.ti.com/lit/ds/symlink/sn74hc164.pdf), and the [Arduino Uno R3 pinout](https://docs.arduino.cc/hardware/uno-rev3/). The placement measurements use the fixed-port perspective in [Drawing Layered Graphs with Port Constraints](https://doi.org/10.1016/j.jvlc.2013.11.005). [Eclipse Layout Kernel](https://github.com/eclipse-elk/elk) is an EPL-2.0 reference. Circuit AI uses its own placement and routing code. These tests verify schematic output. Physical operation remains untested.

## December 5 five-part Studio batch

The [prompt and net fixture](five_part_20261205.json) was frozen before the baseline submissions. The [comparison report](five_part_20261205_results.json) records the exact clarifications and the generated terminal groups, visible pin labels, and SVG geometry.

| Check | Previous checkpoint `9224627` | December 5 candidate |
| --- | ---: | ---: |
| Explicit pin prose | 0 / 4 | 4 / 4 |
| Functional prompts | 0 / 2 | 2 / 2 |
| Continuous nets in the new batch | 0 / 35 | 35 / 35 |
| Backend tests | 709 passed | 717 passed |
| Existing Chromium regressions | 387 / 387 nets | 387 / 387 nets |
| 199-component LED bank | 101 / 101 nets | 101 / 101 nets |
| Long ESP32 brief | 97 endpoints, 12 continuous and 18 named-terminal nets | 97 endpoints, 12 continuous and 18 named-terminal nets |
| Published v1 functional / explicit nets | 0 / 4 and 15 / 15 | 0 / 4 and 15 / 15 |
| Published v2 functional / explicit nets | 3 / 3 and 12 / 12 | 3 / 3 and 12 / 12 |

Chromium verified 40 labels, 16 inversion or active-low bubbles, the 13 requested open terminals, and zero unintended contacts. The divider and counter dropped from 20 to 18 undotted crossings and from 8,328 to 7,728 SVG units of wire compared with their initial generated placement. All prior daily batches retained their scores, including the documented December 3 comparator clarification.

Studio's trace control now offers a pin selector. The long ESP32 browser benchmark checked all 21 available ground pins and used the control to focus and scroll to the offscreen `DS1.GND` terminal. Resetting the trace cleared the focus. This navigation works with the existing named-terminal convention. No change to the full ESP32 routing topology was required.

The local classifier adds 12 authored phrases for the clock divider and binary counter. `python training/train.py` reproduced the weights byte for byte. The functional cases follow [TI SN74HC74](https://www.ti.com/lit/ds/symlink/sn74hc74.pdf) and [TI SN74HC161](https://www.ti.com/lit/ds/symlink/sn74hc161.pdf). Pin-level cases also use [TI SN74HC139](https://www.ti.com/lit/ds/symlink/sn74hc139.pdf) and the [Espressif DevKitC V4 guide](https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32/esp32-devkitc/user_guide.html). Orthogonal route comparisons use length and crossings as in the [Monash connector-routing work](https://users.monash.edu/~mwybrow/papers/marriott-diagrams-2014.pdf), with [LGPL-licensed Adaptagrams libavoid](https://github.com/mjwybrow/adaptagrams/blob/master/cola/libavoid/README) reviewed as a reference. Circuit AI uses its own router. Physical operation remains untested.

## December 6 five-part Studio batch

The frozen [prompt and net fixture](five_part_20261206.json) and [comparison report](five_part_20261206_results.json) record the six exact prompts, initial clarification messages, expected and generated parts and terminal groups, and Chromium SVG checks.

| Check | Previous checkpoint `f46849c` | December 6 candidate |
| --- | ---: | ---: |
| Explicit pin prose | 0 / 4 | 4 / 4 |
| Functional prompts | 0 / 2 | 2 / 2 |
| Continuous nets in the new batch | 0 / 27 | 27 / 27 |
| Backend tests | 717 passed | 725 passed |
| Existing Chromium regressions | 387 / 387 nets | 387 / 387 nets |
| 199-component LED bank | 101 / 101 nets | 101 / 101 nets |
| ESP32 long brief | 97 endpoints, 12 continuous nets | 97 endpoints, 12 continuous nets |
| Printed ESP32 terminals for the 18 named nets | 67 | 64 |
| ESP32 undotted crossings | 1 | 1 |
| ESP32 median local render time, 10 warm runs | 302 ms | 347 ms |
| Published v1 functional / explicit nets | 0 / 4 and 15 / 15 | 0 / 4 and 15 / 15 |
| Published v2 functional / explicit nets | 3 / 3 and 12 / 12 | 3 / 3 and 12 / 12 |

The six new circuits matched 36 recorded pin labels, four inversion or active-low bubbles and four requested open pins. All had zero unintended contacts. Prior daily batches retained their scores, including the December 3 comparator clarification. The parser accepts `Install the part as U1`, `Mount the part as U1` and `For net NAME, connect ...` clauses.

The grouped ESP32 renderer attempts to share one named terminal for a local group of pins when the entire panel can route without adding crossings. Named terminals preserve cross-panel electrical identity. The browser benchmark verifies that every wire island uses the intended named terminal, every name is visibly printed, and no wire touches an open terminal or another net. The 30-component brief still depends on named terminals for 18 nets.

The two new functional blocks use 12 authored local classifier examples. `python training/train.py` reproduces the weights. Component references include [TI SN74HC165](https://www.ti.com/lit/ds/symlink/sn74hc165.pdf), [TI SN74HC151](https://www.ti.com/lit/ds/symlink/sn74hc151.pdf), [TI LM358](https://www.ti.com/lit/ds/symlink/lm358.pdf), [Aosong AM2302](https://aosong.com/uploadfiles/2025/04/20250417105409216.pdf) and [Microchip's divider reference](https://developerhelp.microchip.com/xwiki/bin/view/products/amplifiers-linear/analog-sensor-conditioning-circuits/voltage-divider/). Panel routing uses explicit terminal positions, drawing on the [port-constrained layout research](https://doi.org/10.1016/j.jvlc.2013.11.005) and KiCad's [junction and label conventions](https://docs.kicad.org/9.0/en/eeschema/eeschema.html). The [GPL-licensed KiCad source](https://github.com/KiCad/kicad-source-mirror) was a reference. Circuit AI uses its own routing implementation. Physical behavior remains outside this verification.

## December 7 five-part Studio batch

The [frozen prompts and expected pin groups](five_part_20261207.json) and [comparison report](five_part_20261207_results.json) contain all six cases. The previous checkpoint requested clarification for each case. The candidate generated all six through Studio's normal Generate button. Chromium checked the parts, physical pin labels, requested open pins, inversion markings, net continuity, crossings, junction dots and unintended contacts.

| Check | Previous checkpoint `ce81ec5` | December 7 candidate |
| --- | ---: | ---: |
| Explicit pin prose | 0 / 4 | 4 / 4 |
| Functional prompts | 0 / 2 | 2 / 2 |
| Continuous nets in the new batch | 0 / 30 | 30 / 30 |
| Backend tests | 725 passed | 732 passed |
| Existing Chromium regressions | 387 / 387 nets | 387 / 387 nets |
| 199-component LED bank | 101 / 101 nets | 101 / 101 nets |
| Long ESP32 brief | 97 endpoints, 12 continuous nets and 18 named-terminal nets | 97 endpoints, 12 continuous nets and 18 named-terminal nets |
| Published v1 functional prompts / explicit nets | 0 / 4 and 15 / 15 | 0 / 4 and 15 / 15 |
| Published v2 functional prompts / explicit nets | 3 / 3 and 12 / 12 | 3 / 3 and 12 / 12 |

Studio displayed a nominal 11.00 ms pulse for the TLC555CP circuit with 100 kΩ and 100 nF. The calculation is gated by the generated pin groups, supply range and valid timing values. Its final placement reduced undotted crossings from 12 to 4 and wire length from 6,518 to 3,812 SVG units compared with the first working draft. The SN74HC164 circuit exposes QA and QH from a common serial data and clock input. The other four circuits exercise explicit prose, including the Arduino Mega Rev3 alias and an inductor value written in millihenries.

The local classifier adds 12 authored phrases. Local retraining reproduced all three weight files byte for byte. Previously published independent fixtures were held out unchanged. Across the seven recorded daily batches, explicit cases passed 29 / 29 and functional cases passed 14 / 15. The remaining daily miss is the December 3 comparator clarification. The ESP32 case still uses named terminals on 18 nets. These checks cover schematic generation and routing. Physical operation and larger circuit sizes remain unverified.

Component grounding used [TI's TLC555 documentation](https://www.ti.com/lit/ds/symlink/tlc555.pdf), [SN74HC164 documentation](https://www.ti.com/lit/ds/symlink/sn74hc164.pdf), and [SN74HC266 documentation](https://www.ti.com/lit/ds/symlink/sn74hc266.pdf). The placement comparison used crossing count and route length, as in the [port-constrained layout research](https://doi.org/10.1016/j.jvlc.2013.11.005). The [EPL-2.0 Eclipse Layout Kernel](https://github.com/eclipse-elk/elk) was reviewed as an open-source reference. Circuit AI uses its own router.

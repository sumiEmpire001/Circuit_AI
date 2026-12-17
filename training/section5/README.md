# CircuitLM Section 5 dataset and sentence reader

The archive section5.jsonl.xz contains 100,000 unique synthetic requests with expected components, pin groups, constraints, operation and sentence labels. Read one JSON object per line after XZ decompression. The SHA-256 in manifest.json covers the complete uncompressed stream in order. This dataset is counted independently of older corpora. No third-party model, hosted inference, scraped image or video was used for fitting.

| Category | Records | Scope |
| --- | ---: | --- |
| Basic electronics | 8,000 | Indicators and passive ladder |
| Arduino | 12,000 | USB controllers, switch, potentiometer |
| ESP32 and IoT | 10,000 | DevKitC V4 sensor inputs and indicator hardware |
| Sensors and modules | 12,000 | Water, light, sound and soil |
| Analog | 8,000 | Filters, comparator and timer |
| Digital | 8,000 | NAND, Schmitt inverter and XOR |
| Power | 8,000 | Rectifier, diode protection and regulator |
| Motors and robotics | 6,000 | Motor protection, servo and motor driver |
| Communication | 5,000 | I²C and parallel display interfaces |
| Industrial and appliance controls | 5,000 | Bench fan panel, pushbutton and pilot circuit |
| Household design | 5,000 | Isolated DC lighting and ventilation models |
| Conversational and imperfect phrasing | 8,000 | Parts-first sensor requests and informal openings |
| Fault correction | 5,000 | Explicit restoration of a missing connection |

There are 33,600 functional synthesis requests, 61,400 explicit wiring requests and 5,000 repair requests. Repairs identify both intended terminals. They do not test autonomous fault diagnosis. These are schematic exercises with 5–10 installed parts and 47 catalog types across the corpus. The industrial and home subsets exclude mains work, protective system design and safety-rated controls. ESP32 tasks do not train network software.

## Training and controls

The new local multinomial naive Bayes classifier uses the first five words, first word, list and pin markers to classify a sentence as inventory, functional goal, wire instruction or repair. Only the train split contributes counts. The previously trained goal classifier, controller compiler, explicit pin parser and electrical checks remain responsible for graph construction. The classifier has no authority to choose a pin by itself. The pipeline is restricted to supported phrase forms. It does not learn arbitrary topology from prose.

Family assignment precedes randomization. Each category has an 80/10/10 train, validation and test split. 18 families train, 13 validate and 13 test. The generator rejects any repeated prompt ignoring case and any cross-split collision of component references, part types and sorted pin groups, both with and without values. There are 9,371 distinct configurations and 2,458 after discarding values. These counts retain reference and GPIO names. Related circuits may still share motifs. The counts are not graph-isomorphism classes.

The family definitions use existing local recipes, examples and the module compiler plus new explicit net groups. Some evaluation targets therefore share code with synthesis, and all three splits share phrasing templates. The split applies to this training run only. Existing software already supports some of the held-out circuits. For natural wording evidence use the separately authored Studio cases and earlier language benchmark.

Run from the repository root with development dependencies installed.

```sh
python -m training.section5.train --out /tmp/section5.jsonl.gz
python -m training.section5.evaluate training/section5/section5.jsonl.xz validation
python -m training.section5.evaluate training/section5/section5.jsonl.xz test
python -m pytest -q
# With Studio on port 8765
PYTHONPATH=.:scripts python scripts/nano_browser.py --fixture training/benchmarks/parts_first6.json
PYTHONPATH=.:scripts python scripts/nano_browser.py --wired --fixture training/benchmarks/brief_wires3.json
```

## Results

Two independent builds matched the weights and manifest byte for byte. The old checkpoint a98a692 returned 58 matching graphs and 9,942 clarifications on the 10,000 test prompts. The revised local draft path matched 80,000 training, 10,000 validation and 10,000 test graphs, including 54,400 correct test sentence roles. Each exact result checks component type and supported value, reference, every endpoint group and basic electrical errors. Repairs also require a restoration note. No hardware operation, firmware behavior, free-text notes or rendered SVG is scored by the corpus evaluation. The original validation run exposed a prefix parsing error and missing USB metadata in the generated targets. Both were corrected before the test split was scored.

The nine new Studio Generate cases used exactly five distinct types each. All nine originally returned HTTP 422. The six parts-first cases now pass 3/3 functional and 3/3 pin-specific. Three explicit wired cases also pass. A first layout rerun showed one undotted crossing each for the switched filter and protected drive. Folding the series path over the shared return reduced their combined drawn length from 5,029 to 2,024 SVG units. The final batch has 43 continuous signal or power nets and 12 intentionally named supply nets with 53 visible rail labels. No unintended contacts, pin-label errors, incorrect dots or undotted crossings were detected. Strict fully wired diagrams are 3/9. See studio_results.json and the two fixtures for inputs, expected groups, failures and actual outputs.

Regression results include 864 passing tests, the eight-part Nano alarm, 43 earlier five-part Studio cases, 395 frontend nets across 34 designs up to 199 components, and 60 seeded variations with 557 continuous signals. ESP32 retains one undotted crossing across 97 endpoints. Published v1 and v2 prompt interpretation remains 0/4 and 3/3, with 27/27 reference nets routed. The separate unfamiliar sensor wording benchmark stays at 14/18.

## Grounding

The [Espressif DevKitC V4 guide](https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32/esp32-devkitc/user_guide.html), [Arduino analog input](https://docs.arduino.cc/tutorials/uno-rev3-smd/AnalogInput), [TI NAND datasheet](https://www.ti.com/lit/ds/symlink/sn74hc00.pdf), and [existing pin sources](../STATION_CHECKS.md) informed the interfaces. [CircuitFormer](https://arxiv.org/abs/2605.05773) was reviewed for related work on graph generation. All corpus sentences are synthesized locally. Ratings, polarity, power budget, operating limits and actual hardware revisions still require review.

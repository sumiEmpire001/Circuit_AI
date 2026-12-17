# GitHub firmware demos

Audited 118 owner repositories, including Circuit AI. The inventory used default-branch filename and hardware keyword checks for the other 110 public repositories and connected GitHub metadata, code search and README or commit review for seven private repositories. No private files are included. This is a snapshot. Other branches, forks, inaccessible or unindexed files and external hardware are outside its coverage. A software title, a simulated decision or a portable C++ library without a pin map does not establish an electrical design.

Eight public Arduino sketch families contain concrete Uno and classic ESP32 pin assignments. See sources.json for exact revisions, paths and extracted constants. The source repositories remain unchanged. These are educational indicator demos. No real pump, fan, haptic driver, mains connection, gas detector or calibrated cold-chain alarm is inferred.

| Repository | Uno R3 | ESP32 DevKitC V4 GPIO | Meaning in order |
| --- | --- | --- | --- |
| accessible-doorbell | D2, D8, D9, D10 | 27, 18, 19, 21 | Button, visual, haptic and audio LEDs |
| coldchain-recorder | A0, D8 | 34, 18 | Temperature knob and alarm LED |
| energy-pulse-monitor | D2, D8 | 27, 18 | Simulated pulse button and activity LED |
| greenhouse-controller | A0, A1, D8, D9 | 34, 35, 18, 19 | Temperature and moisture knobs, fan and pump LEDs |
| irrigation-scheduler | A0, D7, D8 | 34, 4, 18 | Moisture knob, tank switch, pump LED |
| sensorfleet | A0, D8 | 34, 18 | Simulated soil reading knob and alert LED |
| water-level-watch | D2, D3, D8 | 26, 27, 18 | Ultrasonic trigger, echo and pump LED |
| workshop-air-watch | A0, D8 | 34, 18 | Simulated PPM knob and warning LED |

The pin choices come from the sketches. The schematic assumes USB power, low-current LEDs with one 470 ohm resistor each and 10 kohm linear potentiometers where needed. The wiper capacitor is optional and included only on request. The Uno's 5V output can be unused on USB. The classic ESP32 header map is specific to DevKitC V4. Verify board revision, ADC range, sensor thresholds, ratings and polarity. This implementation cannot establish physical wiring from the firmware alone.

The ESP32 ultrasonic circuit uses a separate regulated 5 V supply for the module, common ground and a 2.2 kohm / 3.3 kohm Echo divider, nominally 3.0 V at 5 V input. Verify 1% resistor tolerances and trigger compatibility before use. See [Adafruit sonar pinouts](https://learn.adafruit.com/ultrasonic-sonar-distance-sensors/pinouts), [Espressif headers](https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32/esp32-devkitc/user_guide.html), [Uno R3](https://docs.arduino.cc/resources/pinouts/A000066-full-pinout.pdf), [button pull-ups](https://docs.arduino.cc/built-in-examples/digital/InputPullupSerial) and [ADC limits](https://docs.espressif.com/projects/esp-idf/en/v4.4/esp32/api-reference/peripherals/adc.html).

## Local training

Run python -m training.projects.train from the repository root. It generates 3,072 text requests from 48 descriptions, eight request phrases, four word orders and two boards per project family. The project matcher learns log-count word weights adjusted for terms shared across topics. A separate evidence gate rejects low-confidence descriptions. The compiler binds the selected firmware pin map to explicit component and net rules. No pretrained weights or third-party inference service is involved.

For source refresh only, run python -m training.projects.extract /path/to/owner/checkouts with all eight repositories in sibling directories. Review the diff against the firmware behavior, supply requirements and reference cases before retraining. The extractor is specific to these sketches and does not interpret arbitrary C++. Do not update test pin assignments automatically from training data.

## Checks

Run python -m training.projects.evaluate and, with Studio on port 8765, PYTHONPATH=.:scripts python scripts/project_browser.py. The latter submits requests through Generate and verifies component sets, values, visible pin markings, exact endpoint groups, continuity, dots, unintended contacts, crossings and intentionally named power labels.

- The baseline f17f690 returned 21 clarifications. The new implementation passed all 16 project/board combinations plus five distinct five-part cases (3 functional and 2 explicit). Each five-part fixture also has five distinct part types. The other demos retain their actual component counts. The hand-authored references are in training/benchmarks/github_projects.json. The Uno D2 button reference was corrected after a collision with the D2 LED reference in the initial test generator, and both versions were rescored. Studio results are in studio_results.json.
- Across all 21 cases, 85 continuous nets and 37 named power nets cover 288 labeled terminals. All 114 named rail endpoints are labeled. No crossings or unintended contacts were detected. The strict all-wire metric is 85/122 nets, 0/21 sheets. The project selector was separately exercised on all 16 combinations.
- The earlier name-free phrases in unseen.json were used for development after initial misses. Those 16 now pass. A separate holdout.json scored 12/16 across eight new phrasings and both boards. The chilled storage and workshop ventilation requests needed clarification. These results are application graph comparisons, not physical hardware tests.
- The first unrestricted matcher interfered with unrelated prompts. Restricting the fallback vocabulary restored the ESP32 wiring suite and earlier controller prompts. The earlier isolated ESP32 benchmark still has one undotted crossing. Published v1 and v2 interpretation stays at 0/4 and 3/3. The separate 18-phrase sensor test stays at 14/18.

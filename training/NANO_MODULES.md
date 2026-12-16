# Classic Nano peripheral synthesis, December 16

Baseline ae91b3b. The previous eight-device alarm parser required the numbered list and specific behavior prose. The classifier accepts only reviewed aliases. Neither path could compose the five new requests. CircuitLM now compiles complete peripheral clauses, reserves explicit pins and I2C first, then allocates remaining analog and digital pins in order. It reports these choices and keeps the original alarm parser for the detailed behavior brief. This is local graph synthesis with unchanged model weights. No inference service or new training data was used.

## Scope

Use a USB-powered 5 V classic Arduino Nano. The new path supports KS0048 or an analog water level sensor, five KS0349 modules, LM35DZ and LM35DT, HC-SR04, 1602 I2C LCD, active-HIGH 5 V buzzer module with driver, pushbutton using INPUT_PULLUP, and active-high LED branches with explicit resistors. Name each pin after the module or allow automatic assignment. Repeat devices by quantity or by listing them separately. For example, try “Arduino Nano with two HC-SR04 sensors, KS0349 photocell and LM35DZ on A2”. Only D2–D12 are allocated. A4/A5 are reserved when the display is present.

A custom interface such as “Classic Nano, custom 5V analog sensor Soil42 with VCC GND and AO pins on A6” is a user declaration. Treat its rating, output range and terminal names as unverified until checked against the actual board. Only external connections are shown. Firmware, sensor calibration, current budget, I2C pull-ups and physical operation need separate verification. A bare buzzer, unrecognized device, ambiguous board variant, missing LED resistor or conflicting pins should trigger clarification. Unsupported wording still exists. The design schema retains its 200-component limit.

## Reproduction and results

Run the app on port 8765. With Playwright and Chromium available, run python scripts/nano_browser.py. The five inputs and expected nets were written before the first submission in benchmarks/five_part_20261216.json. See the matching results file for every baseline error, actual pin group and visible pin label. All five were development cases after the initial run. Existing published holdouts are unchanged.

| Check | Outcome |
| --- | --- |
| Studio functional | 0/2 to 2/2 |
| Studio explicit | 0/3 to 3/3 |
| Signals on those five | 25/25 continuous with zero crossings, incorrect dots, unintended contacts or overlapping net label pairs |
| Intentional power labels | 39/39 printed at the terminals on 10 named rails |
| Strict wire-only score including power | 25/35 nets, 0/5 sheets with every net physically drawn |
| python -m scripts.nano_variations | 60/60 seeded combinations, 557 continuous signals, zero crossings. Geometry only |
| Pin capacity exercise | 15 parts, 19 continuous signals, two named rails |
| python -m pytest -q | 801 passed, two dependency deprecation warnings |
| Browser smoke and frontend_benchmark | Passed mobile, import, edits, downloads, original alarm. 395/395 nets across 34 cases including a 199-part LED bank |
| esp32_browser_benchmark | 30 components, 97 pin endpoints, 12 continuous nets, 18 named nets, one undotted crossing |
| published_benchmark v1 and v2 | Exact prompts 0/4 and 3/3. With reference netlists 15/15 and 12/12 nets routed |

Unresolved v1 cases include the high-pass section, filtered divider, Uno pull-down and LM358N amplifier. The routing test supplies their expected connections. Its score cannot establish correct natural-language interpretation.

## Sources

- [Classic Nano pinout](https://docs.arduino.cc/resources/pinouts/A000005-full-pinout.pdf) and [Arduino AVR core](https://github.com/arduino/ArduinoCore-avr/blob/master/variants/eightanaloginputs/pins_arduino.h)
- [Keyestudio KS0349 projects 19–22 and 24](https://docs.keyestudio.com/projects/KS0349/en/latest/KS0349.html) and [KS0048](https://docs.keyestudio.com/projects/KS0048/en/latest/docs/KS0048.html)
- [TI LM35 package differences](https://www.ti.com/lit/ds/symlink/lm35.pdf) and [HC-SR04 interface](https://cdn.sparkfun.com/datasheets/Sensors/Proximity/HCSR04.pdf)
- [Wybrow, Marriott and Stuckey, Incremental Connector Routing](https://users.monash.edu/~mwybrow/papers/wybrow-gd-2005.pdf) for obstacle-aware routing background. The ordered channel algorithm here is an independent implementation for facing pin rows with unobstructed gaps. Other placements retain existing search and repair.

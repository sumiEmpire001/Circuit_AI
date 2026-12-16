# Studio controller checks

Baseline 294011e. CircuitLM's local compiler recognizes USB-powered classic Nano and Uno R3 module requests, pin-first and device-first expressions, and functional sensor clauses before or after a parts list. Firmware behavior is recorded for review. Unknown parts and unsupported signals still require clarification. The compiler and routing rules changed. No pretrained weights or inference service are involved.

## Pin evidence

- [Arduino Nano A000005](https://docs.arduino.cc/resources/pinouts/A000005-full-pinout.pdf) and [KiCad module symbol](https://github.com/KiCad/kicad-symbols/blob/4e17d7595f9691d45d97aea8ad64572652fb5bed/MCU_Module.lib) for the current classic layout and header numbering. Use D and A labels on the board. The header numbers in Studio are module symbol numbers, not ATmega package pins.
- [Arduino Uno R3 A000066](https://docs.arduino.cc/resources/pinouts/A000066-full-pinout.pdf) for the board markings, A0–A5 and A4 SDA / A5 SCL. This interface exposes used headers. Nano A6 and A7 have no corresponding Uno R3 pins.
- [Espressif DevKitC V4](https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32/esp32-devkitc/user_guide.html) for both 19-pin headers. The tests independently compare all 38 positions. Other DevKit layouts need separate verification.
- [TI LM35](https://www.ti.com/lit/ds/symlink/lm35.pdf) specifies 1 VS, 2 VOUT, 3 ground for LM35DZ TO-92 and 1 VS, 2 ground, 3 VOUT for LM35DT TO-220.
- [HC-SR04](https://cdn.sparkfun.com/datasheets/Sensors/Proximity/HCSR04.pdf) for VCC, TRIG, ECHO, GND from left to right with transducers facing the viewer and the connector below. The logical symbol may reorder its signals. The printed position stays fixed.
- [Keyestudio KS0349](https://docs.keyestudio.com/projects/KS0349/en/latest/KS0349.html) for the active buzzer and the analog temperature, rotation, light, sound and soil moisture modules. Use the marked S, + and − connectors. [KS0061](https://docs.keyestudio.com/_/downloads/KS0061/en/latest/pdf/) documents the 5 V LCD's SDA, SCL, VCC, GND functions. No numeric header order is assumed.
- [KS0048](https://docs.keyestudio.com/projects/KS0048/en/latest/docs/KS0048.html) is a 5 V water sensor reference. [SunFounder](https://docs.sunfounder.com/projects/vincent-kit/en/latest/components/component_water_module.html) documents a 3.3–5 V S/+/- module. The ESP32 brief requires a 3.3 V compatible part. An arbitrary sensor photo or generic model name does not establish its rating.
- [DHT22](https://learn.adafruit.com/dht/connecting-to-a-dhtxx-sensor) has VCC, DATA, unused, GND on the bare package. [PIR notes](https://learn.adafruit.com/pir-passive-infrared-proximity-motion-sensor/connecting-to-a-pir) explain differing header orders. [Level translation](https://learn.sparkfun.com/tutorials/bi-directional-logic-level-converter-hookup-guide/all.pdf) distinguishes LV and HV sides. Exact modules for the generic buzzer, backpack, relay, PIR, MQ-6 and IR boards remain revision dependent. Do not infer the type or logic level of an HW-484 from its PCB code.
- [Labcenter wiring guide](https://www.labcenter.com/documentation/mergedProjects/Schematic%20Capture%20Manual/GENERAL_CONCEPTS/Wiring_Up.htm) informed the junction-dot convention. Circuit AI draws its own SVG. No Proteus simulation or hardware test was performed.

## Prompt and routing evidence

The prompts are original adaptations of the above circuit families, [Arduino input pull-ups](https://docs.arduino.cc/built-in-examples/digital/InputPullupSerial), [LED indicators](https://docs.arduino.cc/built-in-examples/digital/BlinkWithoutDelay) and an [ultrasonic alarm project](https://projecthub.arduino.cc/maitse_0511/monitoring-and-warning-system-using-arduino-ultrasonic-sensor-38a0fd). Different example projects can require different pins. The expected groups were written before entering the prompts in Studio.

Run python scripts/nano_browser.py --fixture training/benchmarks/stations24.json and repeat with stations_holdout6.json against Studio on port 8765. The companion results files store the baseline and reruns. Cases with clarifications count as misses. Every prompt uses exactly five different part types. The checker compares parts, values, complete pin groups, printed labels, geometry, open contacts, junction dots, crossings and each named rail endpoint. It rejects crossings even where they would be electrically unambiguous.

| Batch | Baseline | Revised |
| --- | --- | --- |
| Functional | 1/15 | 15/15 |
| Explicit | 2/15 | 15/15 |
| Total | 3/30 | 30/30 |

The 24 development cases started at 2/24. The additional six were withheld until that implementation passed. They scored 5/6 on first exposure. The sixth missed “on USB” and then showed a crossing where a button GPIO separated the two ultrasonic signals. Grouping the controller's logical pin rows by peripheral fixed the crossing. The rerun of those six is regression evidence. Use fresh prompts for the next independent measurement.

The final sheets contain 144 continuous signal nets and 60 intentionally named power nets. All 258 power endpoints had adjacent labels. Of 546 total labeled terminals, some are logical markings, not manufacturer-numbered pins. The strict all-wire metric remains 144/204 nets and 0/30 fully hardwired sheets. No unexpected contacts, undotted crossings or incorrect junction dots occurred in this batch.

The earlier five cases pass 5/5. The ESP32 test has 97 endpoints, 12 continuous and 18 named nets with one undotted crossing. The wider frontend regression covers 395 nets across 34 fixtures including a 199-part LED bank. Sixty seeded variations have 557 continuous signals. Frozen published v1 and v2 remain 0/4 and 3/3 for exact prompt interpretation, with 15/15 and 12/12 routed reference nets. These results do not establish arbitrary prompt or sensor coverage.

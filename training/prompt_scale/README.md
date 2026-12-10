# CircuitLM training expansion toward 10,000 prompts

The first batch trains a local topology classifier on 1,000 distinct, generated prompts built from ten documented low-voltage circuit families. It has 900 five-component prompts and 100 six-component prompts. Each family has ten electrical configurations, with ten prompt forms per configuration. Two hundred prompts spell out the pin connections as well as the goal and inventory. Each record has an expected component inventory and pin-group graph.

The model learns the relationship between the wording of a request and its topology. The synthesis code resolves the supplied part names and values, checks the compatible topology, and builds a structured netlist from reviewed circuit rules. Explicit pin connections use the general pin parser. A bare inventory returns a circuit-specific question when it can fit several purposes. Household mains installation and mains-powered appliance wiring are outside the trained families. The DC motor and fused indicator examples represent isolated low-voltage subcircuits.

The [batch manifest](manifest.json) records counts and reproducibility hashes. Run the trainer from the repository root. The optional JSON Lines output contains all 1,000 internal records.

```sh
python -m training.prompt_scale.train --corpus /tmp/circuitlm-prompt-batch-01.jsonl
```

## References and labeled circuits

| Families | Circuit grounding |
| --- | --- |
| RC and RL low-pass and high-pass, damped RLC low-pass | [Analog Devices filter lab](https://wiki.analog.com/university/courses/engineering_discovery/lab_5), [University of Wisconsin filter texts](https://www.physics.wisc.edu/courses/home/fall2022/321/sn/IntroductionToModernElectronics_Sprott-searchable.pdf#page=93) and [Iowa State RLC lecture](https://class.ece.iastate.edu/ee508/lectures/EE%205080%20Lect%2022%20Fall%202024.pdf#page=24) |
| Arduino Uno D2 active-high and active-low, filtered A0 potentiometer | [Arduino button wiring](https://docs.arduino.cc/built-in-examples/digital/Button), [Arduino InputPullupSerial](https://docs.arduino.cc/built-in-examples/digital/InputPullupSerial) and [Arduino Analog Input](https://docs.arduino.cc/built-in-examples/analog/AnalogInput) |
| Fused low-voltage LED and manually switched DC motor | Series fuse, switch and current-limit topology, with [TI's inductive load flyback example](https://www.ti.com/lit/ds/symlink/tps2h000-q1.pdf#page=24) for the motor diode orientation |

Training uses original text, circuit graphs and value variations grounded in those references. The source drawings were reviewed for connectivity. Circuit AI draws its own SVGs. Fuses, supplies, diodes, switches and loads still need suitable ratings. No hardware or circuit simulation was run.

## Evaluation and routing

[The benchmark](holdout.json) defines ten independently authored prompts and expected five-part circuits before their first Studio run. Their text and configurations stayed out of the training data. The first candidate passed seven and clarified three. Parser and normalization fixes were then checked against the same frozen ten cases. The published v1 and v2 benchmarks remained untouched.

The renderer compares placement candidates using verified net continuity, unintended contacts, crossings, wire length and sheet size. It tries closer component spacing for small boards and a signal-flow placement for verified filter graphs. Connected nets retain one visible label. The geometry audit also rejects routes that touch a pin on another net or a deliberately open pin. The [routing reference](https://www.adaptagrams.org/documentation/libavoid) describes the trade-off between length, bends and crossings, with [KiCad's junction conventions](https://docs.kicad.org/9.0/en/eeschema/eeschema.html) used for visual conventions.

[Browser comparison](results.json) records the previous checkpoint's clarifications, the resulting nets and the same-design routing measurements. The previous checkpoint passed 0/8 functional and 0/2 pin-prose cases. The candidate passed 8/8 and 2/2 with 34/34 continuous nets. Returning to the previous router with those same netlists keeps the comparison independent of progress in prompt parsing.

| Measurement | Previous checkpoint | Candidate |
| --- | ---: | ---: |
| Median sheet area on the same ten netlists | 1,256,220 SVG units² | 757,500 SVG units² |
| Median routed wire length on those netlists | 4,325 SVG units | 2,361 SVG units |
| Three tested RC/RL layouts combined, undotted crossings | 23 | 3 |
| Existing Chromium net checks | 395/395 | 395/395 |
| Long ESP32 | 97 endpoints with 12 continuous and 18 named-terminal nets | 97 endpoints with 12 continuous and 18 named-terminal nets |
| 199-component LED bank | 101/101 nets | 101/101 nets |
| Published v1 exact functional / explicit nets | 0/4 and 15/15 | 0/4 and 15/15 |
| Published v2 exact functional / explicit nets | 3/3 and 12/12 | 3/3 and 12/12 |

The ten candidate diagrams had zero overlapping net-label pairs. Circuit generation still depends on the supported topology and on the completeness of the user's request. Scores on the ten measured prompts do not establish generalization to unseen families.

## Next dataset batches

The 10,000 target counts distinct prompts with labeled pins and nets. This checkpoint covers 1,000 of them. Additional batches should increase the number of distinct circuit graphs, component counts, patterns of component naming and real request wording. Expand isolated household control and machine subcircuits from manufacturer documentation, add larger Arduino projects with voltage and current constraints, and hold out entire circuit families as benchmark coverage grows. For mains or industrial installations, capture the relevant jurisdiction, electrical supply, exact equipment and project requirements before labeling a reviewed reference circuit.

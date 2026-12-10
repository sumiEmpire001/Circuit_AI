# CircuitLM schematic symbols

CircuitLM uses the local symbol index to resolve a part number or a qualified
KiCad name such as `Sensor:BME280`. An ambiguous part name requires a qualified
name. In a circuit prompt, use a physical pin number when a device repeats a
pin label. A symbol lookup can also be requested without a netlist.

## Source and license

The registry adapts 159 schematic libraries from the KiCad 9.0 series by the
KiCad community. The source filenames and exact SHA-256 fingerprints are in
`app/symbol_data/registry.json.gz`. The derived data is distributed under
CC BY-SA 4.0 with the KiCad library exception. See
[the included license and attribution](../app/symbol_data/LICENSE.txt) and
[the KiCad licensing terms](https://www.kicad.org/libraries/license/).

To rebuild the registry and its vector data with a matching KiCad library
snapshot, run `python training/import_symbols.py /usr/share/kicad/symbols`.

The generated snapshot contains 10,150 named entries, 3,728 distinct symbol
definitions including terminal metadata, and 1,963 distinct vector artworks.
Orderable variants may share the same artwork. The importer selects
single-unit default-style parts with supported primitives and distinct visible
orthogonal pin locations. Symbols with unsupported geometry, stacked or hidden
pins, and multi-unit parts are excluded. Each part keeps the source reference
prefix, pin number and label. The imported definitions are intended for
schematic drafting. Use the manufacturer data for verified package pinouts,
values, electrical ratings and application circuits.

The existing intent classifier handles supported circuit descriptions.
Exact symbol retrieval gives the editor a larger drawing vocabulary.
For a new topology, pin-explicit prompts use this vocabulary without inventing
wires. See the long-prompt regressions in `tests/test_symbol_library.py`.

## Additional upstream symbols and module references

The additive KiCad 9.0.9 import, commit `ad36cd14bcd1b1cd0484f629ccdd3481366f74f3`,
adds 372 names. The original registry and stored schematic IDs stay usable.
The addition records source-library hashes and is covered by the same included
KiCad license. Rebuild it with `python training/import_symbols.py /path/to/kicad9-symbols --additions`.

The module artwork in Circuit AI is original. It makes boards and sensors
recognizable while keeping their electrical terminals and nets explicit. A
generic module drawing illustrates the device type. The exact part and revision
must be known to identify its internal circuit. The water-sensor drawing follows
the documented three-terminal interface and sensing traces of the
[Keyestudio KS0048](https://docs.keyestudio.com/projects/KS0048/en/latest/docs/KS0048.html).
It does not assign that exact board model to an unidentified module.

The Nano classic catalog uses the 30 positions of the KiCad Nano v3.x header
definition, cross-checked with the [Arduino board documentation](https://docs.arduino.cc/hardware/nano/).
The 5V USB rail, 3V3 rail, and both GND header positions remain distinct terminals.
Studio's component library links to the manufacturer's board schematic.
The existing Nano alarm retains all eight components and its original logical nets.

The **SparkFun BME280 SEN-13676 JP2** module is a separate catalog entry from the
bare Bosch BME280 chip. Its six labels come from the downloaded SparkFun EAGLE
connection data. The original SparkFun board schematic is served as a download.
This file is unmodified and licensed CC BY-SA 4.0 by SparkFun Electronics. See
[upstream source](https://github.com/sparkfun/SparkFun_BME280_Breakout_Board/tree/91f0c754a30c304afdd3717e64423aaae459d84a)
and [included license](../app/hardware_data/SparkFun-LICENSE.md).
The Nano's KiCad-derived header metadata uses the included KiCad library terms.
Rebuild the source-backed data with
`python training/import_hardware.py /path/to/kicad-symbols-github /path/to/SparkFun_BME280_Breakout_Board`.

[Fritzing parts](https://github.com/fritzing/fritzing-parts) were reviewed as a
reference for the difference between device artwork and schematic connections.
No Fritzing artwork is redistributed in this update.

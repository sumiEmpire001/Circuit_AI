# Schematic generation and Proteus interchange

## Export contract

`POST /v2/export/edif` accepts a grouped wiring Design from `POST /v2/draft`.
It produces an experimental EDIF 2.0.0 schematic with a single page,
embedded schematic symbols, instances, pin designators, routed wire geometry,
junction marks and named terminals. The Studio button downloads the same API
response. Electrical checks and the source schematic geometry audit run
before export. This path has been round-tripped through an independent
S-expression reader against the source circuit's components and pin groups.

Labcenter documents File → Import ECAD Files for OrCAD v9.2 and 17.2 EDIF2.
The importer compares the created Proteus netlist with the source netlist.
The project has no save-capable Proteus runtime, so import compatibility and
creation of native `.pdsprj` files remain unverified. A save-capable Windows
Proteus runtime and its import comparison are the acceptance test. Electrical
part models and simulation are outside this interchange output.

References:
- [Labcenter EDIF import](https://www.labcenter.com/documentation/mergedProjects/Importer/EDIF/Importing_EDIF_Files.htm)
- [Labcenter EDIF limitations](https://www.labcenter.com/documentation/mergedProjects/Importer/EDIF/Limitations.htm)
- [OrCAD EDIF sample in edif2kicad](https://github.com/svn2github/edif2kicad/blob/07686657cbace8b337ae8d1050cfdf5a60853899/test/BEAGLEBONE_REV_A6A_ORCAD_16_2.EDF)
- [Agni EDIF schematic primer](https://github.com/panyam/agni/blob/cbd131e1d375eaa24bad6e7313a3298f81de4f5d/docsite/content/reference/edif-schematic-primer.md)

## From text to checked circuit blocks

[SchGen](https://github.com/microsoft/SchGen/tree/dbfdec5930da0c675961601acfbb0fe702309d58)
separates functional modules, symbol metadata, circuit construction and
netlist rechecking. Its source code is MIT-licensed. Its referenced design
datasets have separate terms. This work independently implements that
separation in CircuitLM. It uses locally authored examples, existing Circuit
AI pin data and deterministic electrical checks. SchGen's external inference,
pretrained weights, source code and datasets are not dependencies.

`python training/train.py` learns a word-count intent model from
`training/block_intents.json`. The LM35 single-supply output and LM1117 fixed
regulator implementations bind recognized descriptions to named physical
catalog pins. The parser consumes all design clauses in each supported
request. Unhandled instructions go through the existing clarification path.
The repository tests check new phrasings, different packages and values,
unsafe inputs, and exact terminal membership. The existing published-v2
benchmark was used for diagnostics and is not a fresh blinded acceptance
sample after this change.

# CircuitLM schematic vision

Studio's **Inspect symbols in an image** control sends only a selected crop to `POST /v2/vision/symbols`. The model suggests one of nine symbol or wiring-mark classes and can abstain. The score is a model output and is uncalibrated. Suggestions leave the editable design untouched. Full-sheet symbol localization, text reading, package resolution and wire graph extraction remain separate problems.

## Supervised training from scratch

The model normalizes contrasting ink to a 20 × 20 field, then uses a 32-unit ReLU hidden layer and a ten-class softmax. Training starts with seeded random weights and minimizes cross-entropy in mini-batches. The tenth class represents unsupported marks. The synthetic generator draws original strokes and varies size, rotation, stroke width, blur and contrast. The training comparison uses the same optimizer and random seed with 4,000 synthetic crops and then with those crops plus 576 augmented examples from one supplied chart.

[The crop manifest](reference_crops.json) assigns whole source images to either training or evaluation. It uses pixel coordinates `[left, top, right, bottom]` after each label. The second chart and power-supply screenshot are held out of weight fitting. Only the annotation coordinates, learned weights and evaluation results are versioned. The image files are supplied separately.

From the repository root, install the normal requirements and NumPy 2.3.5, then run the trainer with the three original files under their manifest names. Python 3.12 and single-threaded OpenBLAS reproduced the committed weights byte for byte.

```sh
python -m pip install -r requirements.txt numpy==2.3.5
OPENBLAS_NUM_THREADS=1 python -m training.vision.train --references /path/to/reference-images
```

| Fixed evaluation set | Synthetic training only | Synthetic plus one supplied chart |
| --- | ---: | ---: |
| Synthetic holdout crops | 434 / 480 | 440 / 480 |
| Crops from two held-out uploads | 8 / 20 | 8 / 20 |

The final model abstained on 11 supported real crops. It also called one diode a capacitor. Of the ten second-chart crops, Chromium reproduced six correct outcomes through Studio's selection tool, including a dotted junction and an undotted crossing. These scores are crop-level measurements on three supplied sheets. See the [per-class counts and recorded failures](evaluation.json).

## Editable 7805 reference

Select **7805 bridge power supply** in Studio, or submit `Redraw the reference 7805 bridge power supply schematic` through Generate. This manual reference transcription uses the same verified netlist and SVG rendering path as other circuits. It yielded 10 editable parts, 8/8 continuous nets, 4 undotted crossings, no unintended contacts and no overlapping net labels. Browser checks verified TI's TO-220 pins 1 IN, 2 GND and 3 OUT. The partly cropped LED is D5. The source amplitude and frequency, transformer ratio and diode ratings remain unspecified. The screenshot leaves capacitor polarity unmarked. The draft has not been physically tested.

Research references include [the CGHD annotation paper](https://arxiv.org/abs/2107.10373) for separate junction and crossing labels, [KiCad's schematic junction conventions](https://docs.kicad.org/9.0/en/eeschema/eeschema.html), and [Texas Instruments' LM7805 datasheet](https://www.ti.com/lit/ds/symlink/lm340.pdf). [Pillow](https://github.com/python-pillow/Pillow/blob/main/LICENSE) handles decoding and image transforms, and NumPy runs the offline training. Production inference uses the saved CircuitLM weights.

## December 10 checkpoint comparison

The previous public checkpoint `dda5d19` returned HTTP 422 and asked for clarification on the 7805 redraw prompt. The candidate returns the editable transcription with its electrical review notes.

| Check | Previous checkpoint | Candidate |
| --- | ---: | ---: |
| Backend tests passed | 732 | 735 |
| Existing Chromium net checks | 387 / 387 | 387 / 387 |
| 7805 reference nets | 0 / 8 | 8 / 8 |
| 199-component LED bank | 101 / 101 | 101 / 101 |
| Long ESP32 brief | 97 pin endpoints | 97 pin endpoints |
| Published v1 functional prompts / explicit nets | 0 / 4 and 15 / 15 | 0 / 4 and 15 / 15 |
| Published v2 functional prompts / explicit nets | 3 / 3 and 12 / 12 | 3 / 3 and 12 / 12 |

The ESP32 retained 12 continuous nets and 18 nets connected by named terminals. The Studio smoke test covered example loading, drag and edit, SVG and PNG download, editable JSON import, and mobile layout.

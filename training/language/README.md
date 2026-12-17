# Local sensor goal model

Run from the repository root on Python 3.12 with NumPy 2.3.5 installed for fitting.

```sh
python -m training.language.train
python -m training.language.evaluate
python -m pytest -q
# With local Studio running on port 8765 and Chromium available
PYTHONPATH=.:scripts python scripts/nano_browser.py --fixture training/benchmarks/conversation8.json
```

The generator combines six sensing topics, ten wording variants per topic, ten request forms and fifteen inventories per topic. These are synthetic combinations. The 9,000 unique strings have 600 unique goal prefixes and 90 distinct inventories of five parts each. Together with the earlier 1,000 different prompt_scale examples there are 10,000 unique case-folded requests across two training pipelines. This does not imply 10,000 distinct designs.

The new classifier learns the purpose alone. Each goal occurs equally often, so training uses one row per unique goal. The trainer selects topic-specific binary word features, excludes incidental context and fits regularized softmax regression from zero by full-batch gradient descent. Rounded JSON weights are served with the Python standard library. Only a rejected controller list reaches this fallback. The purpose must precede a recognized inventory separator. Unknown goal words, weak evidence and competing topic words cause abstention. The score margin is a heuristic, not a calibrated probability. The existing compiler checks the complete inventory again, including board, pin conflicts, sensor and display requirements. Inferred intent appears in notes. Firmware, thresholds, physical performance and sensor calibration remain unverified.

The training sentences are original. Reference material informed labels and electrical checks. We inspected the [Arduino pull-up schematic](https://github.com/arduino/docs-content/blob/main/content/built-in-examples/02.digital/InputPullupSerial/assets/schematic.png) for the switch-to-ground connection. See [pin sources](../STATION_CHECKS.md) for the Uno, Nano, TI LM35 packages, ultrasonic and Keyestudio interfaces. [Joulin et al.](https://aclanthology.org/E17-2068/) informed the choice to test a compact text classifier. No external weights, external inference, images or videos are used as training inputs.

## Measured against 739000f

The eight new Studio Generate cases were specified before baseline testing. See [inputs and expected nets](../benchmarks/conversation8.json) and [actual results](conversation8_results.json). Cases 1–5 are functional and 6–8 specify signal pins. Cases 1–6 originally returned HTTP 422. The baseline passed 0/5 and 2/3. The rerun passed 5/5 and 3/3. These are development cases. All 39 signal nets were continuous, with 16 intentional named power nets and 72 adjacent rail labels. No unexpected contacts, incorrect dots, polarity errors or undotted crossings were detected. Strict continuous wiring remains 39/55 nets, 0/8 whole sheets.

After fitting, 14/18 unseen purpose phrases were classified correctly. Four abstentions involved warmth, sunny conditions, plant watering and basement leaks. Keep these cases out of fitting. Graph consistency with the original inventory compiler passed 9,000/9,000, a self-check rather than independent accuracy evidence.

843 pytest cases passed including long prompts. Studio smoke tests passed including the eight-part Nano alarm. Previous five-part batches passed 24/24, 6/6 and 5/5. The frontend suite covered 395 nets in 34 designs up to 199 parts. Seeded variations covered 557 signals in 60 designs. ESP32 retained 97 endpoints, 12 continuous nets, 18 named nets and one undotted crossing. Frozen published v1 and v2 exact interpretations remained 0/4 and 3/3 respectively, with all 27 reference nets routed.

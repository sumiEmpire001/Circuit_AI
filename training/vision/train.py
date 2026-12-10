"""Train an original MLP from pixels with deterministic, supervised mini-batches."""
import argparse
import hashlib
import json
import random
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter, ImageOps

from app.schematic_vision import LABELS, features, raw_prediction
from training.vision.synthetic import draw_sample

ROOT = Path(__file__).resolve().parents[2]
LABELS_ORDER = sorted(LABELS)


def read_references(folder):
    manifest = json.loads(Path(__file__).with_name('reference_crops.json').read_text())
    result = {split: [] for split in manifest}
    for split, sheets in manifest.items():
        for filename, annotations in sheets.items():
            with Image.open(folder/filename) as sheet:
                for label, *box in annotations:
                    result[split].append((filename, label, sheet.crop(box).convert('L')))
    return result


def synthesize(seed, copies, held_out=False):
    rng = random.Random(seed)
    return [(label, features(draw_sample(label,rng,held_out)))
            for label in LABELS_ORDER for _ in range(copies)]


def augment(annotated):
    rng = random.Random(115)
    for _, label, crop in annotated:
        background = crop.getpixel((0,0))
        for trial in range(48):
            image = crop
            if trial:
                image = ImageOps.expand(crop, border=5, fill=background)
                image = image.rotate(rng.choice((0,90,180,270))+rng.uniform(-5,5),
                                     resample=Image.Resampling.BICUBIC, fillcolor=background, expand=True)
                if trial%2:
                    image = ImageOps.invert(image)
                if trial%3==0:
                    image = image.filter(ImageFilter.GaussianBlur(.5))
            if (vector := features(image)) is not None:
                yield label, vector


def fit(samples):
    rng = np.random.default_rng(824)
    x = np.array([vector for _, vector in samples], dtype=np.float32)
    y = np.array([LABELS_ORDER.index(label) for label, _ in samples])
    classes = len(LABELS_ORDER)
    w1 = rng.normal(0, .065, (x.shape[1], 32)).astype(np.float32)
    w2 = rng.normal(0, .12, (32, classes)).astype(np.float32)
    b1, b2 = np.zeros(32, np.float32), np.zeros(classes, np.float32)
    for epoch in range(90):
        rate = .095/(1+epoch/45)
        for batch in np.array_split(rng.permutation(len(x)), max(1, len(x)//64)):
            pixels = x[batch]
            hidden = np.maximum(0, pixels @ w1 + b1)
            logits = hidden @ w2 + b2
            probs = np.exp(logits-logits.max(axis=1, keepdims=True))
            probs /= probs.sum(axis=1, keepdims=True)
            probs[np.arange(len(batch)),y[batch]] -= 1
            probs /= len(batch)
            grad = (probs @ w2.T)*(hidden>0)
            w2 -= rate*(hidden.T @ probs + .001*w2)
            b2 -= rate*probs.sum(axis=0)
            w1 -= rate*(pixels.T @ grad + .001*w1)
            b1 -= rate*grad.sum(axis=0)
    return dict(version=1, labels=LABELS_ORDER, minimum_score=.82,
                input_weights=w1.T.round(4).astype(np.float64).round(4).tolist(),
                output_weights=w2.T.round(4).astype(np.float64).round(4).tolist(),
                input_bias=b1.astype(np.float64).round(4).tolist(),
                output_bias=b2.astype(np.float64).round(4).tolist())


def evaluate(model, examples):
    outcomes = []
    for source, expected, vector in examples:
        label, score = raw_prediction(vector, model) if vector is not None else ('other', 0.)
        actual = 'other' if score < model['minimum_score'] else label
        outcomes.append(dict(source=source, expected=expected, actual=actual, score=round(score,4)))
    classes = Counter(row['expected'] for row in outcomes)
    hits = Counter(row['expected'] for row in outcomes if row['expected']==row['actual'])
    return dict(total=len(outcomes), correct=sum(hits.values()),
                by_class={label:[hits[label],count] for label,count in sorted(classes.items())},
                mistakes=[row for row in outcomes if row['expected']!=row['actual']],
                false_junctions=sum(row['expected']=='crossing' and row['actual']=='junction' for row in outcomes))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--references', type=Path, required=True, help='Folder of supplied images with manifest filenames')
    parser.add_argument('--output', type=Path, default=ROOT/'app/schematic_vision_weights.json')
    parser.add_argument('--report', type=Path, default=Path(__file__).with_name('evaluation.json'))
    args = parser.parse_args()
    reference = read_references(args.references)
    synthetic = synthesize(514, 400)
    augmented = list(augment(reference['training']))
    for label, vector in synthetic:
        if vector is None:
            raise ValueError(f'Empty generated crop for {label}')
    synthetic_test = [('synthetic', label, vector) for label, vector in synthesize(8402, 48, True)]
    image_test = [(source, label, features(image)) for source, label, image in reference['evaluation']]
    baseline, candidate = fit(synthetic), fit(synthetic+augmented)
    model = json.dumps(candidate,separators=(',',':'))+'\n'
    report = {
        'training': {'synthetic':len(synthetic), 'reference_crops':len(reference['training']), 'augmented':len(augmented),
                     'reference_sha256':{name:hashlib.sha256((args.references/name).read_bytes()).hexdigest()
                                         for name in sorted({n for rows in reference.values() for n, _, _ in rows})}},
        'weights_sha256':hashlib.sha256(model.encode()).hexdigest(),
        'baseline': {'synthetic':evaluate(baseline,synthetic_test), 'images':evaluate(baseline,image_test)},
        'candidate': {'synthetic':evaluate(candidate,synthetic_test), 'images':evaluate(candidate,image_test)},
    }
    args.output.write_text(model)
    args.report.write_text(json.dumps(report,indent=2)+'\n')
    for family in ('baseline','candidate'):
        print(family, {suite:f"{result['correct']}/{result['total']}" for suite,result in report[family].items()})


if __name__ == '__main__':
    main()

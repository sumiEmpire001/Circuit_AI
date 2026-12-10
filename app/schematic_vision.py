"""Independently trained symbol crop classifier. Scores never create nets."""
import io
import json
import math
from collections import Counter
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageChops, ImageOps

SIDE = 20
MAX_PIXELS = 4_000_000
FORMATS = {'PNG', 'JPEG', 'WEBP'}
LABELS = {
    'ac_source': 'Sinusoidal AC source', 'capacitor': 'Unmarked capacitor',
    'crossing': 'Wire crossing without a dot', 'diode': 'Diode', 'ground': 'Ground symbol',
    'junction': 'Junction with a dot', 'led': 'Light-emitting diode', 'resistor': 'Resistor',
    'transformer': 'Transformer', 'other': 'Other or unsupported',
}


def features(image):
    """Find contrasting ink against the crop border and preserve its aspect ratio."""
    gray = ImageOps.grayscale(image)
    border = Counter(gray.crop((0, 0, gray.width, 1)).get_flattened_data())
    for box in [(0, gray.height-1, gray.width, gray.height), (0, 0, 1, gray.height),
                (gray.width-1, 0, gray.width, gray.height)]:
        border.update(gray.crop(box).get_flattened_data())
    background = border.most_common(1)[0][0]
    if max(border.values()) < sum(border.values()) / 6:
        background = sorted(border.elements())[sum(border.values()) // 2]
    ink = ImageChops.difference(gray, Image.new('L', gray.size, background))
    span = ink.getextrema()[1]
    if span < 30:
        return None
    ink = ink.point([0 if value < max(30, span*.27) else min(255, int(value*255/span))
                     for value in range(256)])
    bounds = ink.getbbox()
    if not bounds or min(bounds[2]-bounds[0], bounds[3]-bounds[1]) < 3:
        return None
    ink = ink.crop(bounds)
    ink.thumbnail((SIDE-2, SIDE-2), Image.Resampling.LANCZOS)
    if max(ink.size) < SIDE-2:
        ratio = (SIDE-2)/max(ink.size)
        ink = ink.resize(tuple(max(1, round(edge*ratio)) for edge in ink.size), Image.Resampling.BILINEAR)
    canvas = Image.new('L', (SIDE, SIDE))
    canvas.paste(ink, ((SIDE-ink.width)//2, (SIDE-ink.height)//2))
    return [v/255 for v in canvas.get_flattened_data()]


def decode_crops(data, boxes):
    with Image.open(io.BytesIO(data), formats=list(FORMATS)) as raw:
        if raw.width*raw.height > MAX_PIXELS:
            raise ValueError('Reference image exceeds 4 megapixels.')
        if getattr(raw, 'is_animated', False):
            raise ValueError('Use a still PNG, JPEG or WebP image.')
        image = ImageOps.exif_transpose(raw).convert('RGBA')
    bg = Image.new('RGBA', image.size, 'white')
    bg.alpha_composite(image)
    for x, y, width, height in boxes:
        if x+width > bg.width or y+height > bg.height:
            raise ValueError('A selection is outside the image.')
        yield bg.crop((x, y, x+width, y+height)).convert('RGB')


@lru_cache(maxsize=1)
def weights():
    return json.loads(Path(__file__).with_name('schematic_vision_weights.json').read_text())


def raw_prediction(vector, model):
    hidden = [max(0., bias+sum(w*v for w, v in zip(row, vector)))
              for row, bias in zip(model['input_weights'], model['input_bias'])]
    scores = [bias+sum(w*v for w, v in zip(row, hidden))
              for row, bias in zip(model['output_weights'], model['output_bias'])]
    best = max(range(len(scores)), key=scores.__getitem__)
    score = 1/sum(math.exp(s-scores[best]) for s in scores)
    return model['labels'][best], score


def inspect_symbol(image):
    vector = features(image)
    if vector is None:
        return dict(label=None, score=None, description='No clear symbol in this selection')
    model = weights()
    label, score = raw_prediction(vector, model)
    if label == 'other' or score < model['minimum_score']:
        return dict(label=None, score=None, description='Uncertain or unsupported symbol')
    return dict(label=label, score=round(score, 3), description=LABELS[label])

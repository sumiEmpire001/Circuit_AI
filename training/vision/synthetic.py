"""Original vector strokes for the isolated-glyph training data."""
from PIL import Image, ImageDraw, ImageFilter, ImageOps


def draw_sample(label, rng, held_out=False):
    image = Image.new('L', (88, 88), 247)
    draw = ImageDraw.Draw(image)
    width = rng.randint(2, 5)
    black = rng.randrange(5, 55)
    arm = rng.randint(29, 38)
    radius = rng.randint(15, 20)
    def line(*points):
        draw.line([(x+44, y+44) for x, y in points], fill=black, width=width)
    def rect(x, y, a, b):
        draw.rectangle((x+44, y+44, a+44, b+44), outline=black, width=width)
    def ring(x, y, r, fill=None):
        draw.ellipse((x+44-r,y+44-r,x+44+r,y+44+r), outline=black, width=width, fill=fill)
    if label == 'resistor':
        line((-arm,0),(-19,0))
        line((19,0),(arm,0))
        if rng.random() < .35:
            line((-19,0), *[(x, (-1)**index*8) for index,x in enumerate(range(-15,20,6))], (19,0))
        else:
            rect(-19,-6,19,6)
    elif label == 'capacitor':
        gap = rng.randint(4, 7) + int(held_out)
        line((-arm,0),(-gap,0))
        line((gap,0),(arm,0))
        line((-gap,-radius),(-gap,radius))
        line((gap,-radius),(gap,radius))
    elif label in ('diode','led'):
        y = rng.randint(10, 14)
        line((-arm,0),(-12,0))
        line((-12,-y),(-12,y),(11,0),(-12,-y))
        line((11,-y),(11,y))
        line((11,0),(arm,0))
        if label == 'led':
            for x in (-15,-2):
                line((x,-16),(x+11,-29),(x+4,-26))
                line((x+11,-29),(x+9,-21))
            if rng.random() < .36:
                ring(0,0,18)
    elif label == 'ac_source':
        ring(0,0,radius)
        line((-arm,0),(-radius,0))
        line((radius,0),(arm,0))
        line((-11,1),(-7,-3),(-3,-5),(1,-3),(5,3),(8,4),(12,-1))
    elif label in ('junction','crossing'):
        line((-arm,0),(arm,0))
        line((0,-arm if label=='crossing' or rng.random()<.65 else 0),(0,arm))
        if label == 'junction':
            ring(0,0,width+rng.randint(1,4),black)
    elif label == 'ground':
        line((0,-arm),(0,2))
        for y, span in zip((2,10,18), (radius, radius-6, radius-12)):
            line((-span,y),(span,y))
    elif label == 'transformer':
        for sign in (-1,1):
            for start in (-24,-12,0,12):
                box = (44+sign*13-7,44+start,44+sign*13+7,44+start+14)
                draw.arc(box, 270 if sign==-1 else 90, 450 if sign==-1 else 270, fill=black, width=width)
            for y in (-24,26):
                line((sign*13,y),(sign*arm,y))
        if rng.random() < .8:
            line((-3,-28),(-3,30))
            line((3,-28),(3,30))
    else:
        shape = rng.randrange(5,8) if held_out else rng.randrange(5)
        if shape == 0:
            rect(-14,-14,14,14)
            line((-arm,0),(-14,0))
            line((14,0),(arm,0))
        elif shape == 1:
            line((-arm,5),(-13,5),(13,-12))
            line((15,5),(arm,5))
        elif shape == 2:
            ring(0,0,17)
            line((-13,-11),(13,11))
            line((-13,11),(13,-11))
        elif shape == 3:
            line((-25,0),(0,0),(0,25))
        elif shape == 4:
            line((-arm,0),(arm,0))
        elif shape == 5:
            ring(0,0,13)
            line((-17,18),(17,18))
        elif shape == 6:
            rect(-15,-12,15,12)
            for x in (-8,0,8):
                line((x,-20),(x,-12))
                line((x,12),(x,20))
        else:
            line((-20,-8),(0,18),(20,-8),(-20,-8))
    image = image.rotate(rng.choice((0,0,0,90,180,270))+rng.uniform(-6 if held_out else -4,6 if held_out else 4),
                         resample=Image.Resampling.BICUBIC,fillcolor=247)
    if rng.random() < .52:
        image = image.filter(ImageFilter.GaussianBlur(rng.uniform(.15,1.10)))
    if rng.random() < .25:
        image = ImageOps.invert(image)
    return image

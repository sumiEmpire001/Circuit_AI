"""Module views drawn inside the routed symbol. Artwork never creates electrical nets."""
from html import escape


def nano():
    pads = ''.join(f'<circle cx="{x}" cy="{14+i*2}" r=".75" fill="#dbc889"/>'
                   for x in (42,58) for i in range(15))
    return ('<rect x="40" y="9" width="20" height="37" rx="2" fill="#30738a"/>'
            '<rect x="46" y="7" width="8" height="8" rx="1" fill="#c4ccd0"/>'
            '<rect x="45" y="26" width="10" height="10" rx="1" fill="#24363b"/>'
            '<circle cx="50" cy="42" r="2" fill="#c4ccd0"/>'+pads)


def water():
    traces = ''.join(f'<path d="M {x} {top} V {bottom}" stroke="#d9be79" stroke-width="1.7"/>'
                     for i,x in enumerate(range(41,61,3))
                     for top,bottom in [(15+i%2*5,43-(1-i%2)*5)])
    return ('<rect x="37" y="9" width="26" height="38" rx="2" fill="#266656"/>'
            '<circle cx="40" cy="13" r="1.2" fill="#e7e8cc"/>'
            '<circle cx="60" cy="13" r="1.2" fill="#e7e8cc"/>'+traces)


def display(oled=False):
    background,screen,ink = ('#315a81','#102037','#bed9f6') if oled else ('#397358','#829f53','#31452e')
    rows = ''.join(f'<rect x="{26+i*3.1}" y="{22+j*8}" width="2.4" height="5" rx=".2" fill="{ink}"/>'
                   for i in range(16) for j in range(2))
    return (f'<rect x="20" y="12" width="60" height="31" rx="3" fill="{background}"/>'
            f'<rect x="24" y="17" width="52" height="21" rx="2" fill="{screen}"/>'+rows)


def buzzer():
    return ('<rect x="34" y="10" width="32" height="36" rx="3" fill="#387565"/>'
            '<circle cx="50" cy="26" r="11" fill="#283c3d" stroke="#aab6a8"/>'
            '<circle cx="50" cy="26" r="2.2" fill="#d8d9cd"/>'
            '<rect x="46" y="40" width="8" height="3" fill="#24363b"/>')


def ultrasonic():
    return ('<rect x="21" y="13" width="58" height="30" rx="3" fill="#32758a"/>'
            '<circle cx="35" cy="27" r="10" fill="#c3cdcf" stroke="#465c60"/>'
            '<circle cx="65" cy="27" r="10" fill="#c3cdcf" stroke="#465c60"/>'
            '<circle cx="35" cy="27" r="6.3" fill="#6b8285"/>'
            '<circle cx="65" cy="27" r="6.3" fill="#6b8285"/>')


def humidity():
    vents = ''.join(f'<path d="M {x} 20 v 16" stroke="#edf5f2" stroke-width="1.2"/>'
                    for x in range(42,60,3))
    return '<rect x="38" y="10" width="24" height="37" rx="2" fill="#4a8798"/>'+vents


def pir():
    return ('<rect x="31" y="12" width="38" height="33" rx="3" fill="#487b65"/>'
            '<circle cx="50" cy="28" r="13" fill="#deeadc" stroke="#a1af9e"/>'
            '<path d="M 39 28 h 22 M 50 17 v 22 M 42 20 l 16 16 M 42 36 l 16 -16" stroke="#b9c8b8"/>')


def servo():
    return ('<rect x="35" y="17" width="31" height="24" rx="2" fill="#395d94"/>'
            '<path d="M 42 32 L 59 16" stroke="#e4e5dc" stroke-width="5" stroke-linecap="round"/>'
            '<circle cx="49" cy="25" r="3" fill="#bfcbd1"/>')


def climate():
    return ('<rect x="33" y="10" width="34" height="36" rx="3" fill="#974c45"/>'
            '<rect x="45" y="22" width="10" height="10" rx="1" fill="#374547"/>'
            '<circle cx="50" cy="25" r="1.4" fill="#b5b9ad"/>'
            '<path d="M 37 14 h 5 M 58 14 h 5 M 38 41 h 24" stroke="#dabb76" stroke-width="2"/>')


def gas():
    return ('<rect x="34" y="10" width="32" height="37" rx="2" fill="#487b65"/>'
            '<circle cx="50" cy="27" r="11" fill="#c4cbca" stroke="#495e5e"/>'
            '<circle cx="50" cy="27" r="7" fill="none" stroke="#6d817c" stroke-dasharray="1 1"/>')


def analog_board(element):
    return ('<rect x="32" y="10" width="36" height="34" rx="3" fill="#34483c"/>'
            '<path d="M 37 17 v 4 m 0 4 v 4 m 0 4 v 4" stroke="#dfc57c" stroke-width="3"/>'+element)


def to92():
    return ('<path d="M 43 27 v 17 M 50 27 v 17 M 57 27 v 17" stroke="#73787c" stroke-width="2"/>'
            '<path d="M 38 29 V 13 Q 50 5 62 13 V 29 Z" fill="#343e44"/>')


ART = {
    'lm35dz': to92,
    'ks0349_soil': lambda: '<path d="M 40 9 h20 v35 l-6 5 V24 h-8 v25 l-6 -5 Z" fill="#7a6936" stroke="#d5b95b"/>',
    'ks0349_rotation': lambda: analog_board('<circle cx="53" cy="26" r="11" fill="#a5aaa5"/><path d="M53 26 l6 -7" stroke="#253c42" stroke-width="3"/>'),
    'ks0349_temperature': lambda: analog_board('<path d="M49 34 V24 H57 V34" fill="none" stroke="#b8babb"/><circle cx="53" cy="21" r="6" fill="#639acf"/>'),
    'ks0349_photocell': lambda: analog_board('<circle cx="53" cy="26" r="11" fill="#dfa060"/><path d="M48 20 v12 h3 V20 h4 v12 h3 V20" fill="none" stroke="#913a2d"/>'),
    'ks0349_sound': lambda: analog_board('<circle cx="53" cy="26" r="10" fill="#cdcac3"/><circle cx="53" cy="26" r="6" fill="#292828"/>'),
    'arduino_nano_classic': nano,
    'ks0061': display,
    'ks0349_buzzer': buzzer,
    'water_level_analog': water,
    'lcd1602_i2c_5v': display,
    'ssd1306_i2c_3v3': lambda: display(oled=True),
    'active_buzzer_5v': buzzer,
    'hc_sr04': ultrasonic,
    'dht22_bare': humidity,
    'hc_sr501': pir,
    'sg90_external': servo,
    'servo_generic': servo,
    'sparkfun_bme280_sen13676': climate,
    'mq6_module': gas,
}


def artwork(part, x, y, width, scale=1):
    draw = ART.get(part)
    if draw is None:
        return ''
    return (f'<g data-hardware-art="{escape(part)}" transform="translate({x+width/2-50*scale} {y}) '
            f'scale({scale})" aria-hidden="true">{draw()}</g>')

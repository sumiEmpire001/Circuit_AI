"""Import reference metadata and the original SparkFun schematic from pinned sources."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT/'app/hardware_data'
NANO_COMMIT = '4e17d7595f9691d45d97aea8ad64572652fb5bed'
BME_COMMIT = '91f0c754a30c304afdd3717e64423aaae459d84a'
BME_PATH = 'Hardware/SparkFun_BME280_Breakout.sch'


def git_file(repo, commit, filename):
    return subprocess.check_output(['git','-C',str(repo),'show',f'{commit}:{filename}'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kicad_symbols',type=Path)
    parser.add_argument('sparkfun_bme280',type=Path)
    args = parser.parse_args()
    legacy = git_file(args.kicad_symbols,NANO_COMMIT,'MCU_Module.lib').decode()
    block = re.search(r'^DEF Arduino_Nano_v2\.x .*?^ENDDEF',legacy,re.M|re.S)[0]
    assert 'ALIAS Arduino_Nano_v3.x' in block
    nano_header = {pin:signal for signal,pin in re.findall(r'^X (\S+) (\d+) ',block,re.M)}
    if len(nano_header)!=30:
        raise ValueError('Expected all 30 classic Nano header positions')
    # Keep each physical pad distinct, including both RESET and GND contacts.
    aliases = {'D1/TX':'D1','D0/RX':'D0','+5V':'5V'}
    seen = set()
    nano = {}
    for pin,signal in sorted(nano_header.items(),key=lambda pair:int(pair[0])):
        label = aliases.get(signal,signal.lstrip('~'))
        logical = label+'2' if label in seen else label
        seen.add(label)
        nano[logical] = pin

    source = git_file(args.sparkfun_bme280,BME_COMMIT,BME_PATH)
    board = ET.fromstring(source)
    header = {}
    for net in board.findall('./drawing/schematic/sheets/sheet/nets/net'):
        for pin in net.findall('.//pinref[@part="JP2"]'):
            number = pin.get('pin')
            if number in header:
                raise ValueError('SparkFun header pin is assigned more than once')
            header[number] = net.get('name')
    if set(header)!=set('123456'):
        raise ValueError('Expected all six SparkFun JP2 terminals')
    info = {
        'nano': {'source':f'https://github.com/KiCad/kicad-symbols/blob/{NANO_COMMIT}/MCU_Module.lib',
                 'manufacturer_schematic':'https://docs.arduino.cc/resources/schematics/A000005-schematics.pdf',
                 'header':nano},
        'sparkfun_bme280': {
            'source':f'https://github.com/sparkfun/SparkFun_BME280_Breakout_Board/blob/{BME_COMMIT}/{BME_PATH}',
            'license':'https://creativecommons.org/licenses/by-sa/4.0/',
            'header':dict(sorted(header.items())), 'sha256':hashlib.sha256(source).hexdigest(),
        },
    }
    DATA.mkdir(exist_ok=True)
    (DATA/'headers.json').write_text(json.dumps(info,indent=2)+'\n')
    (DATA/'SparkFun_BME280_Breakout.sch.gz').write_bytes(gzip.compress(source,mtime=0))
    (DATA/'SparkFun-LICENSE.md').write_bytes(git_file(args.sparkfun_bme280,BME_COMMIT,'LICENSE.md'))


if __name__ == '__main__':
    main()

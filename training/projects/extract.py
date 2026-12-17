"""Extract numeric pin facts only from the owner's public IndicatorDemo-style sketches."""
import json
import re
import subprocess
from pathlib import Path
import sys

KEYS = {
    'accessible-doorbell':'BUTTON_PIN VISUAL_LED HAPTIC_LED AUDIO_LED',
    'coldchain-recorder':'TEMP_POT ALARM_LED',
    'energy-pulse-monitor':'PULSE_PIN ACTIVITY_LED',
    'greenhouse-controller':'TEMPERATURE_POT MOISTURE_POT FAN_LED PUMP_LED',
    'irrigation-scheduler':'MOISTURE_POT TANK_SWITCH PUMP_LED',
    'sensorfleet':'SENSOR_POT ALERT_LED',
    'water-level-watch':'TRIGGER_PIN ECHO_PIN PUMP_LED',
    'workshop-air-watch':'PPM_POT WARNING_LED',
}
FILE = Path(__file__).with_name('sources.json')


def extract(root):
    result = {}
    for name,names in KEYS.items():
        def git(*args):
            return subprocess.check_output(['git','-C',str(root/name),*args],text=True).strip()
        revision = git('rev-parse','HEAD')
        path, = [p for p in git('ls-tree','-r','--name-only',revision).splitlines() if p.endswith('.ino')]
        code = git('show',revision+':'+path)
        esp,uno = code.split('#if defined(ARDUINO_ARCH_ESP32)')[1].split('#endif')[0].split('#else')
        record = dict(revision=revision,path=path)
        for board,section in [('esp',esp),('uno',uno)]:
            pins = dict(re.findall(r'([A-Z_]+)\s*=\s*(A?\d+)\b',section.split(';')[0]))
            if sorted(pins)!=sorted(names.split()) or len(set(pins.values()))!=len(pins):
                raise ValueError('Review pin assignments for '+name)
            record[board] = pins
        result[name] = record
    FILE.write_text(json.dumps(result,indent=2)+'\n')


if __name__=='__main__':
    extract(Path(sys.argv[1]))

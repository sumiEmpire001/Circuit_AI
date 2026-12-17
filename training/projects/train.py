"""Train from the checked pin snapshot. Only local standard-library code is used."""
from collections import Counter
from itertools import product
import hashlib
import json
import math
from pathlib import Path

from training.projects.extract import FILE

DESCRIPTIONS = {
    'accessible-doorbell': ['accessible doorbell','doorbell notification for visual haptic and audio alerts','door bell accessibility indicator','accessible bell with three indicator lights'],
    'coldchain-recorder': ['coldchain recorder','cold chain recorder','cold chain temperature logger','cold storage temperature alarm demo'],
    'energy-pulse-monitor': ['energy pulse monitor','energy meter pulse counter','electricity pulse counter','energy pulse activity indicator'],
    'greenhouse-controller': ['greenhouse controller','greenhouse temperature and moisture demo','green house controller','greenhouse pump and fan indicators'],
    'irrigation-scheduler': ['irrigation scheduler','irrigation schedule demo','soil moisture and tank switch irrigation','irrigation pump recommendation'],
    'sensorfleet': ['sensorfleet','sensor fleet','sensor fleet threshold alert','sensor fleet range monitor'],
    'water-level-watch': ['water level watch','ultrasonic tank level indicator','ultrasonic water tank monitor','water tank level pump recommendation'],
    'workshop-air-watch': ['workshop air watch','workshop air quality monitor','workshop ppm indicator','air quality workshop demo'],
}
# Describe the physical signals separately from the repository title.
FUNCTIONS = {
    'accessible-doorbell':['doorbell with three notification leds','door bell with visual audio and haptic feedback'],
    'coldchain-recorder':['cold storage temperature recorder','temperature excursion logger for refrigerated storage'],
    'energy-pulse-monitor':['electricity meter with pulses','pulse input for energy usage activity'],
    'greenhouse-controller':['temperature and moisture knobs with pump and fan lights','fan and pump led control demo'],
    'irrigation-scheduler':['tank switch with soil moisture control','moisture knob and tank availability switch'],
    'sensorfleet':['soil sensor simulation with threshold alert','soil alert when the reading is out of range'],
    'water-level-watch':['ultrasonic distance monitor with tank indicator','tank level from sonar distance'],
    'workshop-air-watch':['workshop ventilation warning from simulated ppm','air quality display in the workshop'],
}
ASK = ['draw','build','sketch','make the schematic for','show the wiring for','please generate my','i need my','can you draw the']
BOARDS = ['Arduino Uno R3','ESP32 DevKitC V4']
VARIANTS = ['{} on {}','{} using {}','{} with {}','{} for {}']


def examples():
    for name,descriptions in DESCRIPTIONS.items():
        for ask,topic,board,form in product(ASK,descriptions+FUNCTIONS[name],BOARDS,VARIANTS):
            yield form.format(ask+' '+topic,board),name


def train():
    rows = list(examples())
    sources = json.loads(FILE.read_bytes())
    if set(sources)!=set(DESCRIPTIONS):
        raise ValueError('Review the firmware evidence')
    counts = {k:Counter() for k in sources}
    for prompt,label in rows:
        counts[label].update(prompt.lower().split())
    words = sorted(set().union(*counts.values()))
    # Exclude common command words. Dampen terms shared by multiple projects.
    weights = {}
    for key,c in counts.items():
        weights[key] = {w:round(math.log(c[w]+1)*math.log(len(counts)/sum(w in f for f in counts.values())),5) for w in words
                        if c[w] and sum(w in f for f in counts.values())<len(counts)}
    root = Path(__file__).resolve().parents[2]
    data = dict(weights=weights,profiles={k:{b:v[b] for b in ('uno','esp')} for k,v in sources.items()})
    (root/'app/project_model.json').write_text(json.dumps(data,indent=1)+'\n')
    meta = dict(training_prompts=len(rows),distinct_topics=sum(map(len,DESCRIPTIONS.values()))+sum(map(len,FUNCTIONS.values())),
                sha256=hashlib.sha256(json.dumps(rows).encode()).hexdigest())
    FILE.with_name('manifest.json').write_text(json.dumps(meta,indent=2)+'\n')


if __name__=='__main__':
    train()

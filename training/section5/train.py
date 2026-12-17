"""Fit a portable sentence classifier, enforcing family and graph isolation."""
import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import json
import math
from pathlib import Path

from app.brief_reader import features, WEIGHTS
from training.section5.corpus import rows


def graph_key(row,values=True):
    parts = sorted((k,v if values else v[0]) for k,v in row['components'].items())
    nets = sorted(sorted(group) for group in row['nets'])
    return hashlib.sha256(json.dumps([parts,nets]).encode()).digest()


def train(out):
    counts = defaultdict(Counter)
    families = {}
    splits = Counter()
    categories = Counter()
    graphs = {}
    structures = {}
    digest = hashlib.sha256()
    for row in rows():
        split = row['split']
        if families.setdefault(row['family'],split)!=split:
            raise ValueError('Family leaked')
        for store,values in [(graphs,True),(structures,False)]:
            if store.setdefault(graph_key(row,values),split)!=split:
                raise ValueError(('Duplicate graph across splits',row['family']))
        categories[row['category']]+=1
        splits[split]+=1
        line = (json.dumps(row,sort_keys=True)+'\n').encode()
        digest.update(line)
        if out:
            out.write(line)
        if split=='train':
            for label,clause in zip(row['roles'],row['prompt'][:-1].split('. '),strict=True):
                counts[label].update(features(clause))
    if splits != {'train':80000,'validation':10000,'test':10000}:
        raise ValueError(splits)
    vocab = sorted(set().union(*counts.values()))
    # Equal-prior multinomial naive Bayes, 1-count smoothing.
    weights = {label:{word:round(math.log((freq[word]+1)/(sum(freq.values())+len(vocab))),6)
                      for word in vocab} for label,freq in counts.items()}
    WEIGHTS.write_text(json.dumps(weights,sort_keys=True,indent=1)+'\n')
    manifest = dict(sha256=digest.hexdigest(),splits=splits,categories=categories,
                    families=families,distinct_graphs=len(graphs),excluding_values=len(structures))
    Path(__file__).with_name('manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(splits,len(graphs),len(structures))


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--out',type=Path)
    args = parser.parse_args()
    if args.out:
        with gzip.open(args.out,'wb',compresslevel=2) as out:
            train(out)
    else:
        train(None)

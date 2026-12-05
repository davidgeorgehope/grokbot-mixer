#!/usr/bin/env python3
"""One-time: freeze the hill-climb data + split (whole mixes; whole held-out DJs). Refuses to overwrite.
Sources (pro blends only, guarded by protrans/pro_only.py):
  data/joint/   copy of protrans/replica/joint_work_pro (DJ-48's listener-stripped export): placement + length labels
  data/band_rows.json  src2/band_eq.corpus_rows(): per-deck fader + low/mid/high EQ curve params (32) per pro blend
Split (seeded, reproducible):
  fresh   = joint sets fresh/protrans + every band row of a mix/DJ that only appears there  -> only read by final()
  heldout = whole DJs (unseen cohort) + ~25% of each remaining DJ's mixes (seen cohort)
  train   = everything else. Data added later may only go to train (grader hashes the heldout/fresh fixtures).
"""
import json, os, sys, hashlib, random, collections
import numpy as np
HC = os.path.dirname(os.path.abspath(__file__)); M = os.path.dirname(HC)
sys.path[:0] = [os.path.join(M, 'src2'), os.path.join(M, 'protrans')]
import pro_only as PO
OUT = os.path.join(HC, 'split.json')
if os.path.exists(OUT):
    sys.exit('split.json exists: frozen, refusing to overwrite')
mixkey = lambda i: i.rsplit('__', 1)[0]
meta = json.load(open(os.path.join(HC, 'data/joint/meta.json')))
PO.check_sets({m['set'] for m in meta}, 'make_data.joint', allowed=PO.PRO_EVAL_SETS)
import band_eq as B
rows = B.corpus_rows(); PO.check_rows(rows, 'make_data.band')
band = [dict(id=r['id'], dj=str(r['dj']), mix=mixkey(r['id']), x=[None if not np.isfinite(v) else float(v) for v in r['x']],
             v=[None if not np.isfinite(v) else float(v) for v in B.param_vec(r['k'])], blend_bars=float(r['k']['blend_bars'])) for r in rows]
json.dump(dict(params=['/'.join(p) for p in B.PARAMS], rows=band), open(os.path.join(HC, 'data/band_rows.json'), 'w'))

jset = {mixkey(m['id']): m['set'] for m in meta}; jdj = {mixkey(m['id']): m['dj'] for m in meta}
mix_dj = dict(jdj); mix_dj.update({b['mix']: b['dj'] for b in band if b['mix'] not in mix_dj})
dev_djs = collections.Counter(m['dj'] for m in meta if m['set'] == 'dev')
fresh_only_djs = {d for k, d in jdj.items() if jset[k] != 'dev'} - set(dev_djs)
rng = random.Random(20261205)
# unseen-DJ cohort: 3 whole joint DJs with 10..40 dev blends + 2 whole band-only DJs (>=10 rows), seeded
mid = sorted(d for d, n in dev_djs.items() if 10 <= n <= 40); rng.shuffle(mid); unseen = set(mid[:3])
bonly = collections.Counter(b['dj'] for b in band if b['dj'] not in dev_djs and b['dj'] not in fresh_only_djs and b['mix'] not in jset)
bo = sorted(d for d, n in bonly.items() if n >= 10); rng.shuffle(bo); unseen |= set(bo[:2])
assign = {}
for k, d in sorted(mix_dj.items()):
    if jset.get(k) in ('fresh', 'protrans') or d in fresh_only_djs: assign[k] = 'fresh'
    elif d in unseen: assign[k] = 'heldout'
by_dj = collections.defaultdict(list)
for k, d in sorted(mix_dj.items()):
    if k not in assign: by_dj[d].append(k)
for d, ks in sorted(by_dj.items()):
    rng.shuffle(ks); n_h = len(ks) // 4 if len(ks) >= 3 else 0   # DJs with <3 mixes stay in train (many DJs train)
    for i, k in enumerate(ks): assign[k] = 'heldout' if i < n_h else 'train'
cnt = collections.Counter(); per_dj = collections.defaultdict(collections.Counter)
for m in meta:
    s = assign[mixkey(m['id'])]; cnt['joint_' + s] += 1; per_dj[m['dj']]['joint_' + s] += 1
for b in band:
    s = assign[b['mix']]; cnt['band_' + s] += 1; per_dj[b['dj']]['band_' + s] += 1
json.dump(dict(seed=20261205, unseen_djs=sorted(unseen), assign=assign, counts=cnt,
               per_dj={d: dict(c) for d, c in sorted(per_dj.items())},
               mixes={s: sorted(k for k, v in assign.items() if v == s) for s in ('train', 'heldout', 'fresh')}),
          open(OUT, 'w'), indent=1)
print(json.dumps(dict(unseen=sorted(unseen), counts=cnt), indent=1))
for d, c in sorted(per_dj.items(), key=lambda t: -sum(t[1].values())): print(f'{d:32s}', dict(c))

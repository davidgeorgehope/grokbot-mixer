#!/usr/bin/env python3
"""Writes data/render_calib.json: the render checks measured on the PRO's OWN curves (heldout-split pro pairs that have overlay audio and measured band rows;
never the fresh set; NaN params take the train median, the grader's own rule) at the pro's true exit/cue and measured crossfader cross.
Reports pro pass rates of every check under its real clip-gate threshold, and the pro mean penalty per check (the reference a candidate is compared with).
Run once; the file is a locked fixture."""
import json, os, sys, numpy as np
HC = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HC); sys.path.insert(0, os.path.join(os.path.dirname(HC), 'protrans'))
import overlay as OV, render_checks as RC
bd = json.load(open(f'{HC}/data/band_rows.json')); sp = json.load(open(f'{HC}/split.json'))['assign']
c = OV.load(f'{HC}/data/overlay')
V = np.array([[np.nan if v is None else v for v in r['v']] for r in bd['rows']], float)
tr = np.array([sp[r['mix']] == 'train' for r in bd['rows']]); med = np.nanmedian(V[tr], 0)
pk = json.load(open(os.path.join(os.path.dirname(HC), 'protrans/replica/band_eq/pack_v4/pack.json')))
names = ['.'.join(x) for x in __import__('band_eq_frozen').PARAMS]; assert names == list(pk['params']), 'param order differs from pack_v4'
rows = []
for i, r in enumerate(bd['rows']):
    if sp[r['mix']] != 'heldout' or r['id'] not in c: continue
    k = c[r['id']]; v = np.where(np.isnan(V[i]), med, V[i]); xc = None if k['xc'] is None else k['xc'] - k['je']
    rows.append(RC.violations(v, r['blend_bars'], k['ob'], k['ib'], k['A'][0], k['B'][0], xc))
ps = {ch: [RC.pen(x)[ch] for x in rows] for ch in RC.CHECKS}
out = dict(n_pro=len(rows), source='heldout pro pairs with overlay audio + band rows, pro exit/cue/cross, NaN params = train median', p5=pk['p5'], p95=pk['p95'], params=names,
           checks={ch: dict(unit=RC.UNIT[ch], pro_pass=float(np.mean(np.array([x[ch] for x in rows]) <= 1e-9)), pro_pen=float(np.mean(ps[ch])),
                            pro_q95=float(np.percentile([x[ch] for x in rows], 95))) for ch in RC.CHECKS})
json.dump(out, open(f'{HC}/data/render_calib.json', 'w'), indent=1)
for ch, d in out['checks'].items(): print(f"{ch:12s} pro pass {d['pro_pass']:.3f}  pro mean penalty {d['pro_pen']:.3f}  q95 violation {d['pro_q95']:.3f}")

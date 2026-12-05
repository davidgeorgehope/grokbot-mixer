#!/usr/bin/env python3
"""One-time (#80): move the joint placement target to the pro's measured incoming entry (target_fix.py) and rebuild the
training relevance labels (yparts) against it. Split untouched. Originals kept in data/joint_v1/. Refuses to rerun."""
import json, os, sys, shutil
import numpy as np
HC = os.path.dirname(os.path.abspath(__file__)); M = os.path.dirname(HC); P = os.path.join(M, 'protrans')
sys.path[:0] = [HC, P, os.path.join(P, 'replica')]
import pro_only as PO, target_fix as TF, picker_1119 as PK, picker_1119b as PB
J = os.path.join(HC, 'data', 'joint'); V1 = os.path.join(HC, 'data', 'joint_v1')
if os.path.exists(os.path.join(HC, 'data', 'target_shift.json')): sys.exit('already applied')
if not os.path.exists(V1): shutil.copytree(J, V1)
meta = json.load(open(os.path.join(V1, 'meta.json'))); z0 = np.load(os.path.join(V1, 'feats.npz'), allow_pickle=False); z = {k: z0[k] for k in z0.files}
acc = {json.loads(l)['id']: json.loads(l) for l in open(os.path.join(P, 'corpus_v2', 'accepted.jsonl'))}
off = np.concatenate([[0], np.cumsum(z['grp'])]); y = z['yparts'].copy(); shifts = {}
for g, m in enumerate(meta):
    pe, pc, pl = m['pro']; r = acc.get(m['id'])
    f = json.load(open(os.path.join(P, 'corpus_v2', r['feature_path']))) if r else {}
    t0 = max(0.0, float(r['t_b']) - 24.0) if r else 0.0
    s, src = TF.entry_shift(f.get('deck_levels'), (float(r['t_b']) - t0) if r else 24.0, pl)
    shifts[m['id']] = dict(shift=round(s, 3), source=src); m['pro'] = [round(pe + s, 3), round(pc + s, 3), pl]
    sa = (f.get('track_a') or {}).get('sections'); sb = (f.get('track_b') or {}).get('sections')
    if sa is None or sb is None: continue   # no sections on file: keep v1 labels (only fresh-only rows hit this; never trained on)
    ov = float(pl or 16); px = 8 if ov <= 11 else 16 if ov <= 23 else 32
    for j, t in enumerate(m['T']):
        e, ib, X = t['win'][1], t['win'][3], int(t['win'][4]); ex, cue = e - X + 1, ib + 1
        y[off[g] + j] = (PB.rel(PK.acc_err(ex, m['pro'][0], PK.bnd_a(sa))), PB.rel(PK.acc_err(cue, m['pro'][1], PK.bnd_b(sb))), int(X == px))
PO.check_sets({m['set'] for m in meta}, 'make_data_v2', allowed=PO.PRO_EVAL_SETS)
z['yparts'] = y; np.savez_compressed(os.path.join(J, 'feats.npz'), **z)
json.dump(meta, open(os.path.join(J, 'meta.json'), 'w'))
json.dump(shifts, open(os.path.join(HC, 'data', 'target_shift.json'), 'w'))
import collections; c = collections.Counter(v['source'] for v in shifts.values()); sv = [v['shift'] for v in shifts.values()]
print(dict(c), 'shift bars p10/50/90', np.percentile(sv, [10, 50, 90]).round(1).tolist(), 'labels changed', int((y != z0['yparts']).any(1).sum()))

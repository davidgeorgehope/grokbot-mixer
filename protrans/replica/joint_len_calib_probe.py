#!/usr/bin/env python3
"""Offline probe (not shipped): can a per-length price, fitted so the joint picker's own-pick length shares match the pro
rates, remove the 8-bar overuse without hurting placement? Fit on dev (in-sample for the model), test on fresh 100 + dev27/fresh18."""
import json, os, sys, numpy as np, collections
H = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [H, os.path.dirname(H), '/workspace/mixes/src2']
import ridegate_live as R, joint_picker as JP, data_limits as DL
rows = [r for r in R.load_all_built() if r['set'] in ('dev', 'fresh')]
ms, tau = JP.load_live()
def scores(r):
    T = JP.triples(r, {}); Xg = np.array([JP.triple_feats(r, t['ex'], t['cue'], t['X']) for t in T], np.float32)
    return T, JP.ens_scores(ms, Xg)
data = {}
for r in rows:
    try: data[r['id']] = (r['set'], r) + scores(r)
    except Exception as e: pass
P = DL.pro()['len_all']; pro = {x: float(P[str(x)]) for x in (8, 16, 32)}; z = sum(pro.values()); pro = {k: v / z for k, v in pro.items()}
print('pro length share (8/16/32 renormalised)', {k: round(v, 3) for k, v in pro.items()})
off = {8: 0.0, 16: 0.0, 32: 0.0}
def top(i, off):
    s, r, T, S = data[i]; adj = S - np.array([off[int(t['X'])] for t in T]); return T[int(np.argmax(adj))]
dev = [i for i in data if data[i][0] == 'dev']
for it in range(60):
    c = collections.Counter(int(top(i, off)['X']) for i in dev); n = len(dev)
    for L in off: off[L] += 0.5 * (np.log(max(c[L], 1) / n) - np.log(pro[L]))
print('fitted length prices (nats subtracted)', {k: round(v - off[16], 2) for k, v in off.items()})
def report(name, ids):
    for lab, o in (('as is', {8: 0, 16: 0, 32: 0}), ('priced', off)):
        c = collections.Counter(); e = []; 
        for i in ids:
            t = top(i, o); r = data[i][1]; c[int(t['X'])] += 1
            if r.get('pro_out') is not None: e.append((abs(t['ex'] - r['pro_out']), abs(t['cue'] - r['pro_in']), abs(t['X'] - r['pro_ov'])))
        n = len(ids); e = np.array(e).mean(0).round(1).tolist() if e else None
        print(f'{name:12s} {lab:7s} n={n} len share', {k: round(c[k] / n, 2) for k in (8, 16, 32)}, 'err exit/cue/overlap vs pro', e)
fresh = [i for i in data if data[i][0] == 'fresh']
dev27 = [p['id'] for p in json.load(open(os.path.join(H, 'nightly_1125_work/profade_fit/dev27_pairs.json')))]
fresh18 = [json.loads(l)['id'] for l in open(os.path.join(H, 'gate_ckpt/n1127f_joint_r1fix.jsonl'))]
report('dev (fit)', dev); report('fresh 100', fresh); report('dev27', [i for i in dev27 if i in data]); report('fresh18', [i for i in fresh18 if i in data])
json.dump(dict(off={str(k): v for k, v in off.items()}), open(os.path.join(H, 'joint_work/len_calib_probe.json'), 'w'))

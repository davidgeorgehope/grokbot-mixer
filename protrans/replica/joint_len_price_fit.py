#!/usr/bin/env python3
"""Refit the per-length price for a joint pack so the model's own-pick length shares match the pro cross-DJ rates.
Fit on dev OUT-OF-FOLD scores (grouped-by-DJ CV, joint_work/cv_oof<TAG>.json); report on fresh 100, dev27, fresh18 with the full ensemble.
usage: JOINT_TAG=_lb python3 joint_len_price_fit.py <pack_dir>   (writes len_price into <pack_dir>/pack.json)"""
import json, os, sys, glob, gzip, collections
import numpy as np
H = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [H, os.path.dirname(H), '/workspace/mixes/src2']
import joint_picker as J, ridegate_live as R, data_limits as DL
import lightgbm as lgb
TAG = os.environ.get('JOINT_TAG', ''); pack = sys.argv[1]
z, off = J._load(J.WORK); meta = json.load(open(os.path.join(J.WORK, 'meta.json')))
oof = {int(k): np.array(v) for k, v in json.load(open(os.path.join(J.WORK, f'cv_oof{TAG}.json')))['oof'].items()}
ms = [lgb.Booster(model_str=gzip.open(f, 'rt').read()) for f in sorted(glob.glob(os.path.join(J.WORK, f'models{TAG}', 'm*.txt.gz')))]
Lx = [np.array([int(t['win'][4]) for t in m['T']]) for m in meta]
P = DL.pro()['len_all']; pro = {x: float(P[str(x)]) for x in (8, 16, 32)}; zz = sum(pro.values()); pro = {k: v / zz for k, v in pro.items()}
rows = {r['id']: r for r in R.load_all_built() if r['set'] in ('dev', 'fresh', 'protrans')}
def top(S, L, off_):
    return int(np.argmax(S - np.array([off_[int(x)] for x in L])))
dev = [g for g in oof]
off_ = {8: 0.0, 16: 0.0, 32: 0.0}; best = (9e9, dict(off_))
for it in range(600):   # damped fixed point on the shares; keep the iterate with the smallest L1 gap to the pro shares
    c = collections.Counter(int(Lx[g][top(oof[g], Lx[g], off_)]) for g in dev); n = len(dev)
    gap = sum(abs(c[L] / n - pro[L]) for L in off_)
    if gap < best[0]: best = (gap, dict(off_))
    step = 0.5 / (1 + it / 20)
    for L in off_: off_[L] += step * (np.log(max(c[L], 0.5) / n) - np.log(pro[L]))
off_ = best[1]; print('best L1 gap to pro shares', round(best[0], 3))
off_ = {k: round(v - min(off_.values()), 2) for k, v in off_.items()}
print('pro shares', {k: round(v, 3) for k, v in pro.items()}, '\nfitted price (nats subtracted):', off_)
sets_ = {'dev OOF (fit)': dev}
S_full = {}
for g, m in enumerate(meta):
    if m['set'] in ('fresh', 'protrans'): S_full[g] = J.ens_scores(ms, z['X'][off[g]:off[g + 1]])
byid = {m['id']: g for g, m in enumerate(meta)}
dev27 = [json.loads(json.dumps(p))['id'] for p in json.load(open(os.path.join(H, 'nightly_1125_work/profade_fit/dev27_pairs.json')))]
fresh18 = [json.loads(l)['id'] for l in open(os.path.join(H, 'gate_ckpt/n1127f_joint_r1fix.jsonl'))]
def rep(name, gs, Sget):
    for lab, o in (('no price', {8: 0, 16: 0, 32: 0}), ('priced', off_)):
        c = collections.Counter(); e = []
        for g in gs:
            S = Sget(g); k = top(S, Lx[g], o); t = meta[g]['T'][k]['win']; c[int(t[4])] += 1
            pr = meta[g]['pro']
            if pr[0] is not None: e.append((abs(t[1] - t[4] + 1 - pr[0]), abs(t[3] + 1 - pr[1]), abs(t[4] - (pr[2] or 16))))
        n = len(gs); print(f'{name:14s} {lab:8s} n={n} 8/16/32 share', [round(c[x] / n, 2) for x in (8, 16, 32)], 'err exit/cue/overlap', np.array(e).mean(0).round(1).tolist())
rep('dev OOF (fit)', dev, lambda g: oof[g])
rep('fresh 100', [g for g in S_full if meta[g]['set'] == 'fresh'], lambda g: S_full[g])
rep('official 33', [g for g in S_full if meta[g]['set'] == 'protrans'], lambda g: S_full[g])
rep('dev27 (OOF)', [byid[i] for i in dev27 if byid.get(i) in oof], lambda g: oof[g])
rep('fresh18', [byid[i] for i in fresh18 if i in byid], lambda g: S_full[g])
pj = os.path.join(pack, 'pack.json'); d = json.load(open(pj)); d['len_price'] = {str(k): v for k, v in off_.items()}; d['note'] = (d.get('note') or '') + ' | len_price fitted on dev OOF to pro length shares'
json.dump(d, open(pj, 'w'), indent=1)

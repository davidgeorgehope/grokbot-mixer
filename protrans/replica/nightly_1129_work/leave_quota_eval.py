"""n1129 decision-level probe for the NEXT idea: per-mix quota on 'leave mid-track' (blend starts > 32 bars before the outgoing
music end) at the DJ-balanced pro rate, alone and jointly with the length quota (6 classes = length x leave). Same scores as quota_eval."""
import json, os, sys, collections
import numpy as np
from scipy.optimize import linear_sum_assignment
H = '/workspace/mixes/protrans/replica'; sys.path.insert(0, H); sys.path.insert(0, os.path.dirname(H))
os.environ.setdefault('JOINT_THREADS', '2')
import joint_picker as J, ridegate_live as R, picker_1119 as P
B = lambda x: 8 if x <= 11 else 16 if x <= 23 else 32
z, off = J._load(J.WORK); meta = json.load(open(os.path.join(J.WORK, 'meta.json')))
oof = {int(k): np.array(v) for k, v in json.load(open(os.path.join(J.WORK, 'cv_oof_r1.json')))['oof'].items()}
ms, _ = J.load_live()
rows = {r['id']: r for r in R.load_all_built() if r['set'] in ('dev', 'fresh', 'protrans')}
S = {}
for g, m in enumerate(meta):
    if m['set'] == 'dev' and g in oof: S[g] = oof[g]
    elif m['set'] in ('fresh', 'protrans'): S[g] = J.ens_scores(ms, z['X'][off[g]:off[g + 1]])
def na(r): return int(r['sa'].get('music_end') or r['sa']['n_bars'])
def leave_w(r, w): return int(na(r) - (int(w[1]) - int(w[4])) > 32)
def leave_p(r): return int(na(r) - (r['pro_out'] - 1) > 32)
def err(r, w):
    X = int(w[4]); return P.acc_err(int(w[1]) - X + 1, r['pro_out'], P.bnd_a(r['sa'])) + P.acc_err(int(w[3]) + 1, r['pro_in'], P.bnd_b(r['sb']))
devg = [g for g in S if meta[g]['set'] == 'dev' and meta[g]['pro'][2]]
dj = collections.Counter(meta[g]['dj'] for g in devg)
def tgt(clsf):
    t = collections.Counter()
    for g in devg: t[clsf(g)] += 1 / dj[meta[g]['dj']]
    s = sum(t.values()); return {c: v / s for c, v in t.items()}
CL = {'len': (lambda r, w: B(int(w[4])), lambda g: B(meta[g]['pro'][2])),
      'leave': (lambda r, w: leave_w(r, w), lambda g: leave_p(rows[meta[g]['id']])),
      'len_x_leave': (lambda r, w: (B(int(w[4])), leave_w(r, w)), lambda g: (B(meta[g]['pro'][2]), leave_p(rows[meta[g]['id']])))}
def quota_pick(gs, cw, T_):
    n = len(gs); raw = {c: T_[c] * n for c in T_}; q = {c: int(np.floor(raw[c])) for c in raw}
    for c in sorted(raw, key=lambda c: raw[c] - q[c], reverse=True)[: n - sum(q.values())]: q[c] += 1
    slots = [c for c in sorted(q, key=str) for _ in range(q[c])]; M = np.zeros((n, n)); best = {}
    for i, g in enumerate(gs):
        r = rows[meta[g]['id']]; T = meta[g]['T']; s = S[g]; top = s.max()
        cls = [cw(r, t['win']) for t in T]
        for c in set(slots):
            idx = [j for j, cc in enumerate(cls) if cc == c]
            best[(g, c)] = max(idx, key=lambda j: s[j]) if idx else None
        for k, c in enumerate(slots): M[i, k] = top - s[best[(g, c)]] if best[(g, c)] is not None else 1e6
    ri, ci = linear_sum_assignment(M)
    return {gs[i]: (best[(gs[i], slots[k])] if best[(gs[i], slots[k])] is not None else int(np.argmax(S[gs[i]]))) for i, k in zip(ri, ci)}
res = {}
for st in ('dev', 'fresh', 'protrans'):
    gs = [g for g in S if meta[g]['set'] == st and meta[g]['pro'][2]]
    bymix = collections.defaultdict(list)
    for g in gs: bymix[meta[g]['id'].rsplit('__', 1)[0]].append(g)
    mixes = np.array([meta[g]['id'].rsplit('__', 1)[0] for g in gs]); um = sorted(set(mixes)); rng = np.random.RandomState(20261129)
    picks = {'joint': {g: int(np.argmax(S[g])) for g in gs}}
    for name, (cw, cp) in CL.items():
        T_ = tgt(cp); pk = {}
        for mx, gg in bymix.items(): pk.update(quota_pick(gg, cw, T_))
        picks['q_' + name] = pk
    o = dict(n=len(gs), pro_leave=round(float(np.mean([leave_p(rows[meta[g]['id']]) for g in gs])), 3))
    base = np.array([err(rows[meta[g]['id']], meta[g]['T'][picks['joint'][g]]['win']) for g in gs])
    for k, pk in picks.items():
        e = np.array([err(rows[meta[g]['id']], meta[g]['T'][pk[g]]['win']) for g in gs])
        lv = np.mean([leave_w(rows[meta[g]['id']], meta[g]['T'][pk[g]]['win']) for g in gs])
        lvh = np.mean([leave_w(rows[meta[g]['id']], meta[g]['T'][pk[g]]['win']) == leave_p(rows[meta[g]['id']]) for g in gs])
        d = e - base; bs = []
        for _ in range(2000):
            pick = rng.choice(um, len(um)); ii = np.concatenate([np.where(mixes == m)[0] for m in pick]); bs.append(d[ii].mean())
        o[k] = dict(place=round(float(e.mean()), 2), leave_share=round(float(lv), 3), leave_hit=round(float(lvh), 3),
                    d_vs_joint=[round(float(d.mean()), 2), round(float(np.percentile(bs, 2.5)), 2), round(float(np.percentile(bs, 97.5)), 2)])
    res[st] = o
res['targets'] = {k: {str(c): round(v, 3) for c, v in tgt(cp).items()} for k, (cw, cp) in CL.items()}
json.dump(res, open(os.path.join(H, 'nightly_1129_work', 'leave_quota_eval.json'), 'w'), indent=1)
print(json.dumps(res, indent=1))

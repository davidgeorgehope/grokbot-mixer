"""n1129 decision-level probe: per-mix blend-length quota for the joint picker (JOINT_LEN_QUOTA idea).
Per mix, lengths are assigned to pairs so the mix's length shares match the pro rate (DJ-balanced, measured on dev training
rows only), maximising the summed model score of the best triple in each assigned length (Hungarian over slots).
Compares: ridegate (fresh/protrans only), joint own pick (live rule, no tau), joint+quota. Dev = r1 OOF scores."""
import json, os, sys, collections
import numpy as np
from scipy.optimize import linear_sum_assignment
H = '/workspace/mixes/protrans/replica'; sys.path.insert(0, H); sys.path.insert(0, os.path.dirname(H))
os.environ.setdefault('JOINT_THREADS', '2')
import joint_picker as J, ridegate_live as R, picker_1119 as P
sys.path.insert(0, os.path.join(H, 'prefs_1127')); import census as C
B = lambda x: 8 if x <= 11 else 16 if x <= 23 else 32
z, off = J._load(J.WORK); meta = json.load(open(os.path.join(J.WORK, 'meta.json')))
oof = {int(k): np.array(v) for k, v in json.load(open(os.path.join(J.WORK, 'cv_oof_r1.json')))['oof'].items()}
ms, _ = J.load_live()
rows = {r['id']: r for r in R.load_all_built() if r['set'] in ('dev', 'fresh', 'protrans')}
pack = R.load_pack()
def err(r, w):
    e, ib, X = w[1], w[3], w[4]
    return P.acc_err(e - X + 1, r['pro_out'], P.bnd_a(r['sa'])), P.acc_err(ib + 1, r['pro_in'], P.bnd_b(r['sb']))
def defwin(r): return ['n', int(r['dex'] + r['dX'] - 1), None, int(r['dcue'] - 1), int(r['dX'])]
S = {}
for g, m in enumerate(meta):
    if m['set'] == 'dev' and g in oof: S[g] = oof[g]
    elif m['set'] in ('fresh', 'protrans'): S[g] = J.ens_scores(ms, z['X'][off[g]:off[g + 1]])
# pro length target: DJ-balanced shares over dev rows
dj_cnt = collections.Counter(meta[g]['dj'] for g in S if meta[g]['set'] == 'dev')
tgt = collections.Counter()
for g in S:
    if meta[g]['set'] == 'dev' and meta[g]['pro'][2]: tgt[B(meta[g]['pro'][2])] += 1 / dj_cnt[meta[g]['dj']]
tot = sum(tgt.values()); TGT = {c: tgt[c] / tot for c in (8, 16, 32)}
print('target (DJ-balanced dev pro shares)', {c: round(v, 3) for c, v in TGT.items()})
def quota_pick(gs):
    n = len(gs); raw = {c: TGT[c] * n for c in TGT}; q = {c: int(np.floor(raw[c])) for c in raw}
    for c in sorted(raw, key=lambda c: raw[c] - q[c], reverse=True)[: n - sum(q.values())]: q[c] += 1
    slots = [c for c in (8, 16, 32) for _ in range(q[c])]
    best = {}
    M = np.zeros((n, n))
    for i, g in enumerate(gs):
        T = meta[g]['T']; s = S[g]
        for c in (8, 16, 32):
            idx = [j for j, t in enumerate(T) if B(t['win'][4]) == c]
            best[(g, c)] = max(idx, key=lambda j: s[j]) if idx else int(np.argmax(s))
        top = s.max()
        for k, c in enumerate(slots): M[i, k] = top - s[best[(g, c)]]
    ri, ci = linear_sum_assignment(M)
    return {gs[i]: best[(gs[i], slots[k])] for i, k in zip(ri, ci)}
res = {}
for st in ('dev', 'fresh', 'protrans'):
    gs = [g for g in S if meta[g]['set'] == st and meta[g]['pro'][2]]
    bymix = collections.defaultdict(list)
    for g in gs: bymix[meta[g]['id'].rsplit('__', 1)[0]].append(g)
    qp = {}
    for mx, gg in bymix.items(): qp.update(quota_pick(gg))
    old = {}
    if st != 'dev':
        rr = [rows[meta[g]['id']] for g in gs]
        for g, d in zip(gs, R.predict_rows(pack, rr)): old[g] = d['win'] if not d.get('is_default') and d.get('win') else defwin(rows[meta[g]['id']])
    acc = collections.defaultdict(list); xs = collections.defaultdict(collections.Counter); sty = collections.defaultdict(collections.Counter)
    for g in gs:
        r = rows[meta[g]['id']]; pb = B(meta[g]['pro'][2])
        cand = dict(joint=meta[g]['T'][int(np.argmax(S[g]))]['win'], joint_quota=meta[g]['T'][qp[g]]['win'], default=defwin(r))
        if g in old: cand['ridegate'] = old[g]
        cand['pro'] = ['n', int(r['pro_out'] - 1 + round(meta[g]['pro'][2])), None, int(r['pro_in'] - 1), int(round(meta[g]['pro'][2]))]
        for k, w in cand.items():
            xs[k][B(w[4])] += 1; sty[k][C.style(r['sa'], r['sb'], w[1] - w[4], w[3], w[4])] += 1
            if k == 'pro': continue
            ee, ce = err(r, w); acc[k + '_place'].append(ee + ce); acc[k + '_exit'].append(ee); acc[k + '_cue'].append(ce)
            acc[k + '_lenhit'].append(int(B(w[4]) == pb)); acc[k + '_exit_hit8'].append(int(ee <= 8)); acc[k + '_cue_hit8'].append(int(ce <= 8))
            acc[k + '_mix'].append(meta[g]['id'].rsplit('__', 1)[0])
    out = dict(n=len(gs), n_mix=len(bymix))
    for k in [k for k in acc if not k.endswith('_mix')]: out[k] = round(float(np.mean(acc[k])), 3)
    # mix-grouped bootstrap: quota minus joint, quota minus ridegate on placement and lenhit
    mixes = np.array(acc['joint_mix']); um = sorted(set(mixes)); rng = np.random.RandomState(20261129)
    for a, b in [('joint_quota', 'joint'), ('joint_quota', 'ridegate'), ('joint', 'ridegate')]:
        for met in ('place', 'lenhit'):
            if a + '_' + met not in acc or b + '_' + met not in acc: continue
            d = np.array(acc[a + '_' + met], float) - np.array(acc[b + '_' + met], float)
            bs = []
            for _ in range(2000):
                pick = rng.choice(um, len(um)); idx = np.concatenate([np.where(mixes == m)[0] for m in pick]); bs.append(d[idx].mean())
            out[f'{a}-{b}_{met}'] = [round(float(d.mean()), 3), round(float(np.percentile(bs, 2.5)), 3), round(float(np.percentile(bs, 97.5)), 3)]
    out['lengths'] = {k: {c: round(v[c] / len(gs), 3) for c in (8, 16, 32)} for k, v in xs.items()}
    out['styles'] = {k: {s: round(c / len(gs), 3) for s, c in sorted(v.items())} for k, v in sty.items()}
    res[st] = out
res['target'] = TGT
json.dump(res, open(os.path.join(H, 'nightly_1129_work', 'quota_eval.json'), 'w'), indent=1)
print(json.dumps(res, indent=1))

#!/usr/bin/env python3
"""Decision-level joint picker vs pro vs default on held-out pro pairs (2026-12-05; issue: pros-only + 'joint is miles off').

Held-out = 'fresh' (100) + 'protrans' (33) groups of the v24 export: never in any pack's training. Plus dev leave-DJ-out OOF.
Live decision is the model's own argmax (no tau abstain since 2026-11-28). Errors are raw bars vs the pro placement.
Usage: joint_vs_pro.py [pack_dir_or_models_dir ...]  -> results/joint_vs_pro_1205.json
"""
import collections, glob, gzip, json, os, sys
import numpy as np
H = '/workspace/mixes/protrans/replica'; sys.path[:0] = [H, os.path.dirname(H)]
import lightgbm as lgb
WORK = os.path.join(H, 'joint_work_pro')
OUT = '/workspace/mixes/protrans/results/joint_vs_pro_1205.json'


def models(d):
    fs = sorted(glob.glob(os.path.join(d, 'm*.lgb.gz')) + glob.glob(os.path.join(d, 'm*.txt.gz')))
    return [lgb.Booster(model_str=gzip.open(f, 'rt').read()) for f in fs]


def lcls(x):
    x = float(x or 16); return 8 if x <= 11 else 16 if x <= 23 else 32


def triple(t):
    w = t['win']; X = int(w[4]); return int(w[1]) - X + 1, int(w[3]) + 1, X


def errs(t, pro):
    ex, cu, X = triple(t); po, pi, pov = pro
    e, c = abs(ex - po), abs(cu - pi); pl = lcls(pov)
    far = e > 16 or c > 16 or {X, pl} == {8, 32}
    return dict(e=e, c=c, X=X, pl=pl, lmatch=int(X == pl), far=int(far), hit=int(e <= 4 and c <= 4 and X == pl),
                end_e=abs((ex + X) - (po + (pov or 16))))


def summ(rows):
    if not rows: return {}
    a = lambda k: [r[k] for r in rows]
    return dict(n=len(rows), far=round(float(np.mean(a('far'))), 3), hit=round(float(np.mean(a('hit'))), 3),
                exit_med=float(np.median(a('e'))), cue_med=float(np.median(a('c'))), exit_mean=round(float(np.mean(a('e'))), 1),
                cue_mean=round(float(np.mean(a('c'))), 1), len_match=round(float(np.mean(a('lmatch'))), 3),
                exit_gt16=round(float(np.mean([r['e'] > 16 for r in rows])), 3), cue_gt16=round(float(np.mean([r['c'] > 16 for r in rows])), 3),
                len_mix={str(k): v for k, v in sorted(collections.Counter(a('X')).items())})


def main(arms):
    meta = json.load(open(os.path.join(WORK, 'meta.json')))
    z = np.load(os.path.join(WORK, 'feats.npz')); grp = z['grp']; off = np.concatenate([[0], np.cumsum(grp)])
    X = np.load(os.path.join(WORK, 'X32.npy'), mmap_mode='r')
    ho = [g for g, m in enumerate(meta) if m['set'] in ('fresh', 'protrans')]
    out = dict(n_heldout=len(ho), pro_len_mix={str(k): v for k, v in sorted(collections.Counter(lcls(meta[g]['pro'][2]) for g in ho).items())},
               dev_pro_len_by_dj={}, arms={})
    dj = collections.defaultdict(collections.Counter)
    for m in meta:
        if m['set'] == 'dev': dj[m['dj']][lcls(m['pro'][2])] += 1
    out['dev_pro_len_by_dj'] = {d: dict(c) for d, c in sorted(dj.items(), key=lambda kv: -sum(kv[1].values()))[:12]}
    out['dev_pro_len_all'] = dict(sum(dj.values(), collections.Counter()))
    per = {'default': [], 'oracle': []}
    for g in ho:
        T, pro = meta[g]['T'], meta[g]['pro']
        d = next(i for i, t in enumerate(T) if t['default'])
        per['default'].append(dict(errs(T[d], pro), set=meta[g]['set'], id=meta[g]['id']))
        E = [errs(t, pro) for t in T]
        per['oracle'].append(dict(min(E, key=lambda r: (r['far'], -r['hit'], r['e'] + r['c'] + 8 * (1 - r['lmatch']))), set=meta[g]['set']))
    for name, d in arms:
        ms = models(d); rows = []
        for g in ho:
            S = np.mean([m.predict(np.asarray(X[off[g]:off[g + 1]]), num_threads=1) for m in ms], axis=0)
            j = int(np.argmax(S)); T = meta[g]['T']
            rows.append(dict(errs(T[j], meta[g]['pro']), set=meta[g]['set'], id=meta[g]['id'], is_default=bool(T[j]['default'])))
        per[name] = rows
        print(name, summ(rows), flush=True)
    for k, rows in per.items():
        out['arms'][k] = dict(all=summ(rows), fresh=summ([r for r in rows if r.get('set') == 'fresh']),
                              protrans=summ([r for r in rows if r.get('set') == 'protrans']),
                              picks_default=round(float(np.mean([r.get('is_default', k == 'default') for r in rows])), 3))
    # head-to-head vs default: who is closer to the pro (exit+cue+8*len miss)
    D = per['default']
    for k, rows in per.items():
        if k in ('default',): continue
        c = lambda r: r['e'] + r['c'] + 8 * (1 - r['lmatch'])
        w = sum(c(a) < c(b) for a, b in zip(rows, D)); l = sum(c(a) > c(b) for a, b in zip(rows, D))
        out['arms'][k]['vs_default'] = dict(closer=w, further=l, tie=len(D) - w - l)
    json.dump(out, open(OUT, 'w'), indent=1)
    print(json.dumps({k: v['all'] for k, v in out['arms'].items()}, indent=1))
    print('pro_len_mix heldout', out['pro_len_mix'], 'dev', out['dev_pro_len_all'])


if __name__ == '__main__':
    arms = [(os.path.basename(a.rstrip('/')), a) for a in sys.argv[1:]]
    main(arms)

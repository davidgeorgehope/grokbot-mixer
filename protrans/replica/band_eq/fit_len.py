#!/usr/bin/env python3
"""BAND_EQ v4 pack (2026-11-29): length-aware pro curves, no templates.
Why: v3's 8 templates pooled short and long pro blends, and its template scorer did no better than the prior (log-loss
1.716 vs 1.717). Long-blend pros behave differently (outgoing bass cut ~-15 dB just after the fader cross, outgoing fader
kept up ~20 bars; short-blend pros barely cut the bass), so each parameter is learned as a function of blend length.
Per parameter, chosen on leave-DJ-out CV (5 GroupKFold folds, MAE):
  kernel  : pro median weighted by a Gaussian in blend length around the planned length X; bandwidth h from the CV grid
            (h = inf is the plain pro median)
  refiner : LightGBM (L1) on pair_feats (X first) -- kept only if it beats the best kernel in >= 4 of 5 folds
Writes pack_v4/pack.json (+ ref_<j>.txt). Box, ~1 min."""
import json, os, sys, numpy as np
sys.path.insert(0, '/workspace/mixes/src2')
import band_eq as B
from sklearn.model_selection import GroupKFold
import lightgbm as lgb
H = os.path.dirname(os.path.abspath(__file__)); PACK = os.path.join(H, 'pack_v4')
HGRID = (2.0, 4.0, 8.0, 16.0, float('inf'))
LGB = dict(n_estimators=200, num_leaves=15, learning_rate=0.05, min_child_samples=30, subsample=0.8, subsample_freq=1,
           colsample_bytree=0.8, verbose=-1, n_jobs=2, random_state=20261129)


def _save(booster, path):
    open(path, 'w').write('\n'.join(l for l in booster.model_to_string().split('\n') if not l.startswith('[determin')))


def main():
    rows = B.corpus_rows(); sys.path.insert(0, '/workspace/mixes/protrans'); __import__('pro_only').check_rows(rows, 'band_eq/fit_len.py')  # pros only (2026-12-05)
    X = np.array([r['x'] for r in rows]); V = np.array([B.param_vec(r['k']) for r in rows]); dj = np.array([str(r['dj']) for r in rows])
    L = X[:, 0]  # pair_feats[0] is the blend length (pro: measured; live: planned)
    folds = list(GroupKFold(5).split(X, V[:, 0], dj))
    hsel, refine, cvrep = [], [], {}
    for j, p in enumerate(B.PARAMS):
        ok = ~np.isnan(V[:, j]); e = {h: [] for h in HGRID}; e['refiner'] = []
        for tr, te in folds:
            tr, te = tr[ok[tr]], te[ok[te]]
            for h in HGRID:
                pred = np.array([B.wmedian(V[tr, j], L[tr], x, h) for x in L[te]])
                e[h].append(float(np.mean(np.abs(pred - V[te, j]))))
            r = lgb.LGBMRegressor(objective='l1', **LGB).fit(X[tr], V[tr, j])
            e['refiner'].append(float(np.mean(np.abs(r.predict(X[te]) - V[te, j]))))
        mae = {k: float(np.mean(v)) for k, v in e.items()}
        hb = min(HGRID, key=lambda h: mae[h])
        use_ref = mae['refiner'] < mae[hb] and sum(a < b for a, b in zip(e['refiner'], e[hb])) >= 4
        hsel.append(hb); refine.append(bool(use_ref))
        cvrep['.'.join(p)] = dict({f'h{h:g}': round(mae[h], 3) for h in HGRID}, refiner=round(mae['refiner'], 3),
                                  use='refiner' if use_ref else f'kernel h={hb:g}', n=int(ok.sum()))
    os.makedirs(PACK, exist_ok=True)
    for f in os.listdir(PACK):
        os.remove(os.path.join(PACK, f))
    for j, r_ in enumerate(refine):
        if r_:
            ok = ~np.isnan(V[:, j]); m = lgb.LGBMRegressor(objective='l1', **LGB).fit(X[ok], V[ok, j]); _save(m.booster_, os.path.join(PACK, f'ref_{j}.txt'))
    pack = dict(version='band_eq_v4_len_2026-11-29', kind='length', n=len(rows), n_djs=int(len(set(dj))), n_feat=int(X.shape[1]),
                params=['.'.join(p) for p in B.PARAMS], h=[None if h == float('inf') else h for h in hsel], refine=refine,
                pro_L=L.round(2).tolist(), pro_V=[[None if v != v else round(float(v), 3) for v in row] for row in V],
                p5=np.round(np.nanpercentile(V, 5, 0), 4).tolist(), p95=np.round(np.nanpercentile(V, 95, 0), 4).tolist(), cv=cvrep)
    json.dump(pack, open(os.path.join(PACK, 'pack.json'), 'w'))
    for k, v in cvrep.items():
        print(f'{k:26s} {v["use"]:14s} ' + ' '.join(f'{a}={b}' for a, b in v.items() if a not in ('use',)))
    for x in (16, 32):
        print(f'X={x}:', {n: round(B.wmedian(V[:, j], L, x, hsel[j]), 2) for j, n in enumerate(pack['params']) if not refine[j]})


if __name__ == '__main__':
    main()

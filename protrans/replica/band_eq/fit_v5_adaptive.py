#!/usr/bin/env python3
"""BAND_EQ v5 candidate pack (2026-11-29): length-aware fit on adaptive deck-sep curves.

Same recipe as pack_v4 (fit_len.py): per-parameter Gaussian kernel in blend length,
LightGBM refiner kept only if it beats the kernel in >= 4 of 5 leave-DJ-out folds.

Training rows are the 553 quality-ok adaptive curves in
protrans/results/adaptive_feat_1129/band_eq_pro.json (issue #27 rebuild).
Pair features still come from the stored corpus_v2 feature JSONs (sections /
pro_decision bars). Does not overwrite pack_v4 or the live default.

Writes pack_v5_adaptive/pack.json (+ ref_<j>.txt). Opt in with BAND_EQ_ADAPTIVE=1
or BAND_EQ_PACK=.../pack_v5_adaptive. Box, ~1 min.
"""
import json, os, sys, numpy as np
sys.path.insert(0, '/workspace/mixes/src2')
sys.path.insert(0, '/workspace/mixes/protrans')
import band_eq as B
import pro_exclusions as E
from sklearn.model_selection import GroupKFold
import lightgbm as lgb

H = os.path.dirname(os.path.abspath(__file__))
PACK = os.path.join(H, 'pack_v5_adaptive')
BEQ = '/workspace/mixes/protrans/results/adaptive_feat_1129/band_eq_pro.json'
FEAT = '/workspace/mixes/protrans/corpus_v2/features'
ACC = '/workspace/mixes/protrans/corpus_v2/accepted.jsonl'
HGRID = (2.0, 4.0, 8.0, 16.0, float('inf'))
LGB = dict(n_estimators=200, num_leaves=15, learning_rate=0.05, min_child_samples=30, subsample=0.8, subsample_freq=1,
           colsample_bytree=0.8, verbose=-1, n_jobs=2, random_state=20261129)


def _save(booster, path):
    open(path, 'w').write('\n'.join(l for l in booster.model_to_string().split('\n') if not l.startswith('[determin')))


def adaptive_corpus_rows():
    """Same filters as B.corpus_rows, but knobs come from the adaptive overlay."""
    excluded = E.excluded_ids(force=True)
    acc = {}
    for line in open(ACC):
        rec = json.loads(line)
        acc[rec['id']] = rec
    beq = json.load(open(BEQ))
    out = []
    for r in beq.get('rows') or []:
        if not (r.get('quality') or {}).get('ok'):
            continue
        rec = acc.get(r['id'])
        if not rec or not B.keep_id(rec, excluded):
            continue
        k = r.get('knobs')
        if not k or k.get('truncated') or not (k.get('q') or {}).get('ok'):
            continue
        feat = json.load(open(os.path.join(FEAT, r['id'] + '.json')))
        pd = feat.get('pro_decision') or {}
        ob, ib = pd.get('outgoing_exit_bar'), pd.get('incoming_cue_bar')
        if ob is None or ib is None:
            continue
        sa = (feat.get('track_a') or {}).get('sections') or {}
        sb = (feat.get('track_b') or {}).get('sections') or {}
        off = k['blend_start'] - B.PRE_BARS
        out.append(dict(id=rec['id'], dj=rec.get('dj'), mix_id=rec.get('mix_id'),
                        x=B.pair_feats(sa, sb, ob + off, ib + off, k['blend_bars']), k=k))
    return out


def main():
    rows = adaptive_corpus_rows()
    if len(rows) < 100:
        raise SystemExit(f'too few adaptive quality-ok rows to fit a pack: {len(rows)}')
    X = np.array([r['x'] for r in rows]); V = np.array([B.param_vec(r['k']) for r in rows]); dj = np.array([str(r['dj']) for r in rows])
    L = X[:, 0]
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
    # only clear this candidate dir, never pack_v4
    for f in os.listdir(PACK):
        os.remove(os.path.join(PACK, f))
    for j, r_ in enumerate(refine):
        if r_:
            ok = ~np.isnan(V[:, j]); m = lgb.LGBMRegressor(objective='l1', **LGB).fit(X[ok], V[ok, j]); _save(m.booster_, os.path.join(PACK, f'ref_{j}.txt'))
    pack = dict(
        version='band_eq_v5_adaptive_2026-11-29', kind='length',
        note='Candidate pack fitted on 553 quality-ok adaptive deck_levels (issue #27). '
             'Off by default; live pack remains pack_v4. Opt in: BAND_EQ_ADAPTIVE=1 or BAND_EQ_PACK.',
        n=len(rows), n_djs=int(len(set(dj))), n_feat=int(X.shape[1]),
        source='protrans/results/adaptive_feat_1129/band_eq_pro.json',
        params=['.'.join(p) for p in B.PARAMS], h=[None if h == float('inf') else h for h in hsel], refine=refine,
        pro_L=L.round(2).tolist(), pro_V=[[None if v != v else round(float(v), 3) for v in row] for row in V],
        p5=np.round(np.nanpercentile(V, 5, 0), 4).tolist(), p95=np.round(np.nanpercentile(V, 95, 0), 4).tolist(), cv=cvrep,
    )
    json.dump(pack, open(os.path.join(PACK, 'pack.json'), 'w'))
    print(json.dumps(dict(version=pack['version'], n=pack['n'], n_djs=pack['n_djs'],
                          n_refine=int(sum(refine)), dest=PACK), indent=1), flush=True)
    for k, v in cvrep.items():
        print(f'{k:26s} {v["use"]:14s} ' + ' '.join(f'{a}={b}' for a, b in v.items() if a not in ('use',)))
    for x in (16, 32):
        print(f'X={x}:', {n: round(B.wmedian(V[:, j], L, x, hsel[j]), 2) for j, n in enumerate(pack['params']) if not refine[j]})


if __name__ == '__main__':
    main()

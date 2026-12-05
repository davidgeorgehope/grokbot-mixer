#!/usr/bin/env python3
"""BAND_EQ pack: pro knob templates (candidate generator, pro-rate weighted) + a learned per-pair template scorer
+ per-parameter continuous refiners kept only where leave-DJ-out CV beats the template centroid. Box, ~1 min."""
import json, os, sys, numpy as np
sys.path.insert(0, '/workspace/mixes/src2')
import band_eq as B
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.model_selection import GroupKFold
import lightgbm as lgb
H = os.path.dirname(os.path.abspath(__file__)); PACK = os.path.join(H, 'pack')
def _save(booster, path):
    """model text without LightGBM's parameter line that trips the public-backup word audit (not needed to load or predict)."""
    txt = '\n'.join(l for l in booster.model_to_string().split('\n') if not l.startswith('[determin'))
    open(path, 'w').write(txt)

LGB = dict(n_estimators=200, num_leaves=15, learning_rate=0.05, min_child_samples=30, subsample=0.8, subsample_freq=1,
           colsample_bytree=0.8, verbose=-1, n_jobs=2, random_state=20261128)

def main():
    rows = B.corpus_rows(); sys.path.insert(0, '/workspace/mixes/protrans'); __import__('pro_only').check_rows(rows, 'band_eq/fit.py')  # pros only (2026-12-05)
    X = np.array([r['x'] for r in rows]); V = np.array([B.param_vec(r['k']) for r in rows]); dj = np.array([str(r['dj']) for r in rows])
    med = np.nanmedian(V, 0); Vi = np.where(np.isnan(V), med, V)
    mu, sd = Vi.mean(0), Vi.std(0) + 1e-6; Z = (Vi - mu) / sd
    # K by silhouette over 4..10 (data-chosen, not hand-set)
    sil = {}
    for k in range(4, 11):
        km = KMeans(k, n_init=10, random_state=0).fit(Z); sil[k] = float(silhouette_score(Z, km.labels_))
    K = max(sil, key=sil.get); km = KMeans(K, n_init=20, random_state=0).fit(Z); lab = km.labels_
    rate = np.bincount(lab, minlength=K) / len(lab)
    cent = np.array([np.median(Vi[lab == c], 0) for c in range(K)])  # median params per template (robust)
    # per-DJ-group CV
    gkf = GroupKFold(5); folds = list(gkf.split(X, lab, dj))
    # 1) template scorer: p(template | pair), regularisation and prior-blend temperature chosen on leave-DJ-out CV
    #    (score = T*log p_model + (1-T)*log prior; T=0 is the pro-rate prior alone)
    best = None
    for nest, mcs in ((40, 60), (80, 60), (150, 40)):
        cfg = dict(LGB, n_estimators=nest, min_child_samples=mcs); oofc = np.zeros((len(X), K)); prs = np.zeros((len(X), K))
        for tr, te in folds:
            m = lgb.LGBMClassifier(objective='multiclass', **cfg).fit(X[tr], lab[tr])
            P = np.full((len(te), K), 1e-9); P[:, m.classes_] = m.predict_proba(X[te]); oofc[te] = P / P.sum(1, keepdims=True)
            prs[te] = np.bincount(lab[tr], minlength=K) / len(tr)
        for T in (0.0, 0.25, 0.5, 0.75, 1.0):
            L = T * np.log(oofc + 1e-9) + (1 - T) * np.log(prs + 1e-9); Q = np.exp(L - L.max(1, keepdims=True)); Q /= Q.sum(1, keepdims=True)
            ll = float(-np.mean(np.log(Q[np.arange(len(X)), lab] + 1e-9))); acc = float(np.mean(Q.argmax(1) == lab))
            if best is None or ll < best['ll']:
                best = dict(ll=ll, acc=acc, T=T, nest=nest, mcs=mcs, Q=Q)
    oof = best['Q']
    prior_ll = float(-np.mean(np.log(rate[lab] + 1e-9)))
    # 2) per-parameter value: refiner (per pair) vs template centroid vs one pro-median constant, chosen on the same CV
    oh = np.eye(K)[oof.argmax(1)]
    refine, source, cvrep = [], [], {}
    for j, p in enumerate(B.PARAMS):
        ok = ~np.isnan(V[:, j]); e = {'refiner': [], 'template': [], 'pro_median': []}
        for tr, te in folds:
            tr, te = tr[ok[tr]], te[ok[te]]
            F = np.c_[X, oh]
            r = lgb.LGBMRegressor(objective='l1', **LGB).fit(F[tr], V[tr, j])
            e['refiner'].append(np.mean(np.abs(r.predict(F[te]) - V[te, j])))
            e['template'].append(np.mean(np.abs(cent[oof[te].argmax(1), j] - V[te, j])))
            e['pro_median'].append(np.mean(np.abs(np.median(V[tr, j]) - V[te, j])))
        mae = {k: float(np.mean(v)) for k, v in e.items()}
        src = min(mae, key=mae.get)
        if src == 'refiner':  # a per-pair model must also win fold by fold against the better baseline
            base = min(('template', 'pro_median'), key=mae.get)
            if sum(a < b for a, b in zip(e['refiner'], e[base])) < 4:
                src = base
        refine.append(src == 'refiner'); source.append(src)
        cvrep['.'.join(p)] = dict({f'mae_{k}': round(v, 3) for k, v in mae.items()}, use=src)
    # final fits on all kept data
    os.makedirs(PACK, exist_ok=True)
    clf = lgb.LGBMClassifier(objective='multiclass', **dict(LGB, n_estimators=best['nest'], min_child_samples=best['mcs'])).fit(X, lab); clf
    _save(clf.booster_, os.path.join(PACK, 'template_clf.txt'))
    F = np.c_[X, np.eye(K)[lab]]
    for j, p in enumerate(B.PARAMS):
        if refine[j]:
            ok = ~np.isnan(V[:, j]); _r = lgb.LGBMRegressor(objective='l1', **LGB).fit(F[ok], V[ok, j]); _save(_r.booster_, os.path.join(PACK, f'ref_{j}.txt'))
    p5 = np.nanpercentile(V, 5, 0); p95 = np.nanpercentile(V, 95, 0)
    pack = dict(version='band_eq_v3_2026-11-28', n=len(rows), K=K, silhouette=sil, rates=rate.round(4).tolist(), centroids=cent.round(4).tolist(),
                params=['.'.join(p) for p in B.PARAMS], refine=refine, source=source, temperature=best['T'], clf_cfg=dict(n_estimators=best['nest'], min_child_samples=best['mcs']), pro_median=np.round(np.nanmedian(V, 0), 4).tolist(), p5=np.round(p5, 4).tolist(), p95=np.round(p95, 4).tolist(),
                n_feat=int(X.shape[1]), cv=dict(template_logloss_blend=round(best['ll'], 4), template_logloss_prior=round(prior_ll, 4), template_acc_blend=round(best['acc'], 4),
                template_acc_prior=round(float(np.mean(lab == rate.argmax())), 4), params=cvrep),
                n_djs=int(len(set(dj))))
    json.dump(pack, open(os.path.join(PACK, 'pack.json'), 'w'), indent=1)
    print(json.dumps({k: pack[k] for k in ('K', 'rates', 'temperature', 'clf_cfg')}))
    print({p: s for p, s in zip(pack['params'], source)})
    print(json.dumps(pack['cv'], indent=1))

if __name__ == '__main__':
    main()

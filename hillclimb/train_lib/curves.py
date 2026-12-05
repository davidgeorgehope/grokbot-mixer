"""Curve trainers. Baseline = length-class medians (BAND_EQ v4 style). Proposer may switch to per-pair models."""
import numpy as np


def length_medians(V, blend_bars, edges):
    cls = np.digitize(blend_bars, edges); glob = np.nanmedian(V, 0)
    med = [np.where(np.isnan(m), glob, m) for m in
           (np.nanmedian(V[cls == k], 0) if (cls == k).any() else glob for k in range(len(edges) + 1))]
    return lambda Xe, Le: np.array([med[k] for k in np.digitize(Le, edges)])


def per_pair_gbm(X, V, blend_bars, cfg, seed, threads):
    """One LightGBM regressor per observed curve param, conditioned on pair features + blend length."""
    import lightgbm as lgb
    L = blend_bars.reshape(-1, 1); Xe = np.hstack([X, L]); models = []
    for j in range(V.shape[1]):
        msk = ~np.isnan(V[:, j])
        if msk.sum() < 20:
            models.append(None); continue
        m = lgb.LGBMRegressor(n_estimators=cfg.get('nest', 80), num_leaves=cfg.get('leaves', 15),
                              learning_rate=cfg.get('lr', 0.05), min_child_samples=cfg.get('mcs', 40),
                              subsample=0.8, subsample_freq=1, colsample_bytree=0.8, verbose=-1,
                              n_jobs=threads, random_state=seed + j)
        m.fit(Xe[msk], V[msk, j]); models.append(m)
    med = np.nanmedian(V, 0)
    def pred(Xe2, Le):
        Z = np.hstack([Xe2, Le.reshape(-1, 1)]); out = np.tile(med, (len(Le), 1))
        for j, m in enumerate(models):
            if m is not None: out[:, j] = m.predict(Z)
        return out
    return pred

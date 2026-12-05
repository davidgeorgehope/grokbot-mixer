"""Placement trainers. The grader never imports this; candidate.fit_placement does."""
import numpy as np


def _bounds(grp):
    return np.r_[0, np.cumsum(grp, dtype=np.int64)]


def _var_const(X, grp, n_var):
    acc = np.zeros(X.shape[1], dtype=np.float64)
    cnt = 0
    i = 0
    for gsz in grp:
        g = int(gsz)
        if g > 1:
            acc += X[i:i + g].std(axis=0)
            cnt += 1
        i += g
    if cnt:
        acc /= cnt
    order = np.argsort(-acc)
    var_idx = order[:int(n_var)]
    var_idx = np.sort(var_idx[acc[var_idx] > 1e-6])
    const_idx = np.flatnonzero(acc <= 1e-6)
    if const_idx.size > 8:
        const_idx = const_idx[:8]
    return var_idx, const_idx


def _ranks(sl):
    g, d = sl.shape
    if g <= 1 or d == 0:
        return np.full((g, d), 0.5)
    order = np.argsort(sl, axis=0, kind='mergesort')
    ranks = np.empty((g, d), dtype=np.float64)
    ranks[order, np.arange(d)] = np.arange(g)[:, None]
    return ranks / (g - 1)


def _augment(X, bounds, var_idx):
    extra = np.full((len(X), len(var_idx)), 0.5, dtype=np.float64)
    if var_idx.size == 0:
        return X
    for a, b in zip(bounds[:-1], bounds[1:]):
        extra[a:b] = _ranks(X[a:b][:, var_idx])
    return np.hstack([X, extra])


def _bounds_keys(Xg, const_idx):
    n = len(Xg)
    if n == 0 or const_idx.size == 0:
        return np.array([0, n], dtype=np.int64)
    keys = np.round(Xg[:, const_idx], 4)
    if n == 1:
        return np.array([0, 1], dtype=np.int64)
    chg = np.any(keys[1:] != keys[:-1], axis=1)
    return np.r_[0, np.flatnonzero(chg) + 1, n].astype(np.int64)


def lambdamart(X, y, grp, sw, cfg, seed, threads):
    import lightgbm as lgb
    n_rank = int(cfg.get('n_rank', 0) or 0)
    var_idx = np.zeros(0, dtype=np.int64)
    const_idx = np.zeros(0, dtype=np.int64)
    Xa = X
    if n_rank > 0:
        var_idx, const_idx = _var_const(X, grp, n_rank)
        Xa = _augment(X, _bounds(grp), var_idx)
    models = []
    gain = list(range(32))
    for i in range(cfg['k']):
        m = lgb.LGBMRanker(objective='lambdarank', n_estimators=cfg['nest'], num_leaves=cfg['leaves'],
                           learning_rate=cfg['lr'], min_child_samples=cfg['mcs'], reg_lambda=cfg['l2'],
                           subsample=cfg['subsample'], subsample_freq=1, colsample_bytree=cfg['colsample'],
                           random_state=seed * 1000 + i, verbose=-1, n_jobs=threads, label_gain=gain)
        m.fit(Xa, y, group=grp, sample_weight=sw); models.append(m.booster_)

    def predict(Xg):
        Z = Xg
        if n_rank > 0:
            Z = _augment(Xg, _bounds_keys(Xg, const_idx), var_idx)
        return np.mean([b.predict(Z, num_threads=threads) for b in models], 0)

    return predict

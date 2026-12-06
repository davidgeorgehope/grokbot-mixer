"""Curve trainers. Includes length medians, per-pair GBM, and Soft-DTW prototype + residual model."""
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


def _wmedian_vec(V, w, fallback):
    out = np.array(fallback, dtype=np.float64)
    for j in range(V.shape[1]):
        col = V[:, j]; msk = ~np.isnan(col)
        if not msk.any(): continue
        v = col[msk]; ww = w[msk]; s = ww.sum()
        if s <= 0:
            out[j] = float(np.median(v)); continue
        order = np.argsort(v); v = v[order]; cw = np.cumsum(ww[order]) / s
        idx = int(np.searchsorted(cw, 0.5))
        out[j] = float(v[idx if idx < len(v) else len(v) - 1])
    return out


def _soft_dtw_dist(A, B, gamma):
    """Vectorized Soft-DTW distance between A (N, T, D) and B (K, T, D)."""
    N, T, D = A.shape; K = B.shape[0]
    diff = A[:, None, :, None, :] - B[None, :, None, :, :]
    C = np.mean(diff * diff, axis=-1)
    R = np.full((N, K, T + 1, T + 1), 1e9, dtype=np.float64)
    R[:, :, 0, 0] = 0.0
    inv_g = 1.0 / max(gamma, 1e-3)
    for i in range(1, T + 1):
        for j in range(1, T + 1):
            a = R[:, :, i - 1, j]
            b = R[:, :, i, j - 1]
            c = R[:, :, i - 1, j - 1]
            m = np.fmin(np.fmin(a, b), c)
            s = np.exp(-(a - m) * inv_g) + np.exp(-(b - m) * inv_g) + np.exp(-(c - m) * inv_g)
            R[:, :, i, j] = C[:, :, i - 1, j - 1] + m - gamma * np.log(s)
    return R[:, :, T, T]


def _fit_soft_dtw_prototypes(V_sub, w_sub, mu, sd, fallback, n_proto, gamma, rng):
    """Cluster curves under Soft-DTW into n_proto shift-invariant weighted-median prototypes."""
    N, P = V_sub.shape
    V_imp = np.where(np.isnan(V_sub), fallback[None, :], V_sub)
    S = ((V_imp - mu[None, :]) / sd[None, :]).reshape(N, 4, P // 4)
    # Soft-DTW k-means++ init
    idx0 = int(rng.choice(N, p=w_sub / w_sub.sum()))
    protos = [V_imp[idx0].copy()]
    for _ in range(1, n_proto):
        B = ((np.array(protos) - mu[None, :]) / sd[None, :]).reshape(len(protos), 4, P // 4)
        d = _soft_dtw_dist(S, B, gamma)
        d_near = np.min(d, axis=1)
        d_near = np.maximum(d_near - d_near.min(), 0.0) + 1e-6
        p = w_sub * d_near; p /= p.sum()
        protos.append(V_imp[int(rng.choice(N, p=p))].copy())
    protos = np.array(protos, dtype=np.float64)
    labels = np.zeros(N, dtype=np.int64)
    for _ in range(8):
        B = ((protos - mu[None, :]) / sd[None, :]).reshape(n_proto, 4, P // 4)
        d = _soft_dtw_dist(S, B, gamma)
        labels = np.argmin(d, axis=1)
        tau = max(float(np.median(d)), 1e-2)
        logits = -(d - d.min(axis=1, keepdims=True)) / tau
        resp = np.exp(np.clip(logits, -30.0, 0.0))
        resp /= resp.sum(axis=1, keepdims=True)
        for c in range(n_proto):
            wc = w_sub * resp[:, c]
            if wc.sum() > 1e-6:
                protos[c] = _wmedian_vec(V_sub, wc, fallback)
    return protos, labels


def soft_dtw_proto(X, V, info, cfg, seed, threads):
    """Soft-DTW canonical prototypes per length class + regularized prototype classifier + shrunk L1 residuals."""
    import lightgbm as lgb
    edges = cfg['len_edges']; n_proto = int(cfg.get('n_proto', 3)); gamma = float(cfg.get('gamma', 0.5))
    alpha = float(cfg.get('alpha', 0.45)); beta = float(cfg.get('beta', 0.2)); dj_pow = float(cfg.get('dj_pow', 0.5))
    blend_bars = info['blend_bars']; djs = info['dj']
    cnt = {}
    for d in djs: cnt[d] = cnt.get(d, 0) + 1
    w_dj = np.array([cnt[d] ** -dj_pow for d in djs], dtype=np.float64)
    w_dj /= w_dj.mean()

    glob_med = _wmedian_vec(V, w_dj, np.nanmedian(V, 0))
    V_fill = np.where(np.isnan(V), glob_med[None, :], V)
    mu = np.mean(V_fill, axis=0)
    sd = np.std(V_fill, axis=0) + 1e-6
    q_lo = np.nanpercentile(V, 2, axis=0)
    q_hi = np.nanpercentile(V, 98, axis=0)

    Z = np.hstack([X, blend_bars.reshape(-1, 1)])
    cls = np.digitize(blend_bars, edges)
    n_cls = len(edges) + 1
    cls_med = []
    cls_protos = []
    cls_clfs = []
    base_tr = np.zeros_like(V_fill)
    rng = np.random.default_rng(seed)

    for k in range(n_cls):
        m = cls == k
        if not m.any():
            cls_med.append(glob_med); cls_protos.append(None); cls_clfs.append(None); continue
        mk = _wmedian_vec(V[m], w_dj[m], glob_med)
        cls_med.append(mk)
        if m.sum() < max(40, n_proto * 12):
            cls_protos.append(None); cls_clfs.append(None)
            base_tr[m] = mk; continue
        protos, labels = _fit_soft_dtw_prototypes(V[m], w_dj[m], mu, sd, mk, n_proto, gamma, rng)
        uniq = np.unique(labels)
        if len(uniq) < 2:
            cls_protos.append(None); cls_clfs.append(None)
            base_tr[m] = mk; continue
        protos = protos[uniq]
        remap = {u: i for i, u in enumerate(uniq)}
        y_c = np.array([remap[l] for l in labels], dtype=np.int64)
        clf = lgb.LGBMClassifier(
            n_estimators=cfg.get('nest', 35), num_leaves=cfg.get('leaves', 7),
            learning_rate=cfg.get('lr', 0.04), min_child_samples=cfg.get('mcs', 50),
            reg_lambda=cfg.get('l2', 12.0), subsample=0.75, subsample_freq=1,
            colsample_bytree=0.7, verbose=-1, n_jobs=threads, random_state=seed * 100 + k
        )
        clf.fit(Z[m], y_c, sample_weight=w_dj[m])
        probs = clf.predict_proba(Z[m])
        base_tr[m] = (1.0 - alpha) * mk[None, :] + alpha * (probs @ protos)
        cls_protos.append(protos); cls_clfs.append(clf)

    res_models = []
    if beta > 0:
        R_tr = V - base_tr
        for j in range(V.shape[1]):
            msk = ~np.isnan(R_tr[:, j])
            if msk.sum() < 50:
                res_models.append(None); continue
            reg = lgb.LGBMRegressor(
                objective='regression_l1', n_estimators=max(20, cfg.get('nest', 35) - 10),
                num_leaves=cfg.get('leaves', 7), learning_rate=cfg.get('lr', 0.04) * 0.75,
                min_child_samples=cfg.get('mcs', 50) + 10, reg_lambda=cfg.get('l2', 12.0),
                subsample=0.75, subsample_freq=1, colsample_bytree=0.7,
                verbose=-1, n_jobs=threads, random_state=seed * 1000 + j
            )
            reg.fit(Z[msk], R_tr[msk, j], sample_weight=w_dj[msk])
            res_models.append(reg)

    def pred(Xe, Le):
        Ze = np.hstack([Xe, Le.reshape(-1, 1)])
        ce = np.digitize(Le, edges)
        out = np.zeros((len(Le), V.shape[1]), dtype=np.float64)
        for k in range(n_cls):
            m = ce == k
            if not m.any(): continue
            mk = cls_med[k]
            if cls_clfs[k] is None:
                out[m] = mk
            else:
                probs = cls_clfs[k].predict_proba(Ze[m])
                out[m] = (1.0 - alpha) * mk[None, :] + alpha * (probs @ cls_protos[k])
        if beta > 0:
            for j, reg in enumerate(res_models):
                if reg is not None:
                    out[:, j] += beta * reg.predict(Ze)
        return np.clip(out, q_lo[None, :], q_hi[None, :])

    return pred


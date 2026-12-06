"""Curve trainers. Includes length medians, per-pair GBM, and Soft-DTW prototype + residual with Conformal Risk Control."""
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


def _dj_folds(djs, n_folds, seed):
    """Assign unique DJs to balanced folds so every validation fold tests unseen DJs."""
    djs_arr = np.asarray(djs)
    uniq, counts = np.unique(djs_arr, return_counts=True)
    rng = np.random.default_rng(seed)
    order = np.argsort(-(counts + rng.uniform(0.0, 0.1, size=len(counts))))
    fold_sizes = np.zeros(n_folds, dtype=np.int64)
    dj_to_fold = {}
    for idx in order:
        f = int(np.argmin(fold_sizes))
        dj_to_fold[uniq[idx]] = f
        fold_sizes[f] += counts[idx]
    return np.array([dj_to_fold[d] for d in djs_arr], dtype=np.int64)


def _fit_soft_dtw_components(Z, V, blend_bars, w_dj, edges, n_proto, gamma, alpha_res, cfg, seed, threads, glob_med, mu, sd):
    import lightgbm as lgb
    cls = np.digitize(blend_bars, edges)
    n_cls = len(edges) + 1
    cls_med = []
    cls_protos = []
    cls_clfs = []
    V_fill = np.where(np.isnan(V), glob_med[None, :], V)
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
        base_tr[m] = (1.0 - alpha_res) * mk[None, :] + alpha_res * (probs @ protos)
        cls_protos.append(protos); cls_clfs.append(clf)

    res_models = []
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

    return cls_med, cls_protos, cls_clfs, res_models


def _eval_components(Ze, Le, edges, cls_med, cls_protos, cls_clfs, res_models, P):
    ce = np.digitize(Le, edges)
    n_cls = len(edges) + 1
    med_out = np.zeros((len(Le), P), dtype=np.float64)
    d_proto = np.zeros((len(Le), P), dtype=np.float64)
    for k in range(n_cls):
        m = ce == k
        if not m.any(): continue
        mk = cls_med[k]
        med_out[m] = mk
        if cls_clfs[k] is not None:
            probs = cls_clfs[k].predict_proba(Ze[m])
            d_proto[m] = (probs @ cls_protos[k]) - mk[None, :]
    d_res = np.zeros((len(Le), P), dtype=np.float64)
    for j, reg in enumerate(res_models):
        if reg is not None:
            d_res[:, j] = reg.predict(Ze)
    return med_out, d_proto, d_res


def _crc_select_weight(V, base_pred, delta_pred, sd, q_lo, q_hi, djs, w_dj, grid, eps_harm, B=0.5):
    """Conformal Risk Control on unseen-DJ harm risk: pick best weight in CRC-safe set."""
    valid = ~np.isnan(V)
    denom = np.maximum(valid.sum(axis=1), 1).astype(np.float64)
    uniq_djs = np.unique(djs)
    M = len(uniq_djs)
    dj_masks = [djs == d for d in uniq_djs]

    def row_err(P):
        Pc = np.clip(P, q_lo[None, :], q_hi[None, :])
        diff = np.where(valid, np.abs(V - Pc) / sd[None, :], 0.0)
        return diff.sum(axis=1) / denom

    e0 = row_err(base_pred)
    harm_mat = np.zeros((M, len(grid)), dtype=np.float64)
    mean_errs = np.zeros(len(grid), dtype=np.float64)
    for gi, lam in enumerate(grid):
        ei = row_err(base_pred + lam * delta_pred)
        mean_errs[gi] = float(np.sum(w_dj * ei) / np.sum(w_dj))
        for di, dm in enumerate(dj_masks):
            h = float(np.mean(ei[dm] - e0[dm]))
            harm_mat[di, gi] = np.fmin(max(h, 0.0), B)

    # Monotonize harm non-decreasing in lam (non-increasing in shrinkage 1 - lam)
    L_mon = np.maximum.accumulate(harm_mat, axis=1)
    crc_risk = (np.sum(L_mon, axis=0) + B) / float(M + 1)
    safe = np.where(crc_risk <= eps_harm)[0]
    if len(safe) == 0:
        return float(grid[0])
    best_idx = safe[int(np.argmin(mean_errs[safe]))]
    return float(grid[best_idx])


def soft_dtw_proto(X, V, info, cfg, seed, threads):
    """Soft-DTW prototypes + L1 residuals with DJ-grouped Conformal Risk Control shrinkage calibration."""
    edges = cfg['len_edges']; n_proto = int(cfg.get('n_proto', 3)); gamma = float(cfg.get('gamma', 0.5))
    alpha = float(cfg.get('alpha', 0.45)); beta = float(cfg.get('beta', 0.2)); dj_pow = float(cfg.get('dj_pow', 0.5))
    blend_bars = info['blend_bars']; djs = np.asarray(info['dj'])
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

    alpha_cal, beta_cal = alpha, beta
    use_crc = bool(cfg.get('crc', 1))
    n_folds = int(cfg.get('crc_folds', 5))
    if use_crc and len(np.unique(djs)) >= max(n_folds, 6):
        folds = _dj_folds(djs, n_folds, seed + 17)
        P = V.shape[1]
        med_oof = np.zeros((len(V), P), dtype=np.float64)
        d_proto_oof = np.zeros((len(V), P), dtype=np.float64)
        d_res_oof = np.zeros((len(V), P), dtype=np.float64)
        for f in range(n_folds):
            tr = folds != f; va = folds == f
            if not va.any() or tr.sum() < 50: continue
            cm, cp, cc, rm = _fit_soft_dtw_components(
                Z[tr], V[tr], blend_bars[tr], w_dj[tr], edges, n_proto, gamma, alpha, cfg, seed + 31 * (f + 1), threads, glob_med, mu, sd
            )
            mo, dp, dr = _eval_components(Z[va], blend_bars[va], edges, cm, cp, cc, rm, P)
            med_oof[va] = mo; d_proto_oof[va] = dp; d_res_oof[va] = dr
        eps_harm = float(cfg.get('crc_eps', 0.04))
        alpha_cal = _crc_select_weight(V, med_oof, d_proto_oof, sd, q_lo, q_hi, djs, w_dj, np.linspace(0.0, 1.0, 41), eps_harm)
        base_oof = np.clip(med_oof + alpha_cal * d_proto_oof, q_lo[None, :], q_hi[None, :])
        beta_cal = _crc_select_weight(V, base_oof, d_res_oof, sd, q_lo, q_hi, djs, w_dj, np.linspace(0.0, 0.8, 33), eps_harm)

    cls_med, cls_protos, cls_clfs, res_models = _fit_soft_dtw_components(
        Z, V, blend_bars, w_dj, edges, n_proto, gamma, alpha_cal, cfg, seed, threads, glob_med, mu, sd
    )

    def pred(Xe, Le):
        Ze = np.hstack([Xe, Le.reshape(-1, 1)])
        mo, dp, dr = _eval_components(Ze, Le, edges, cls_med, cls_protos, cls_clfs, res_models, V.shape[1])
        out = mo + alpha_cal * dp + beta_cal * dr
        return np.clip(out, q_lo[None, :], q_hi[None, :])

    return pred

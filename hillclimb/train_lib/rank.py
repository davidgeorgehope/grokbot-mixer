"""Placement trainers. The grader never imports this; candidate.fit_placement does."""
import numpy as np


def lambdamart(X, y, grp, sw, cfg, seed, threads):
    import lightgbm as lgb
    models = []
    for i in range(cfg['k']):
        m = lgb.LGBMRanker(objective='lambdarank', n_estimators=cfg['nest'], num_leaves=cfg['leaves'],
                           learning_rate=cfg['lr'], min_child_samples=cfg['mcs'], reg_lambda=cfg['l2'],
                           subsample=cfg['subsample'], subsample_freq=1, colsample_bytree=cfg['colsample'],
                           random_state=seed * 1000 + i, verbose=-1, n_jobs=threads, label_gain=list(range(32)))
        m.fit(X, y, group=grp, sample_weight=sw); models.append(m.booster_)
    return lambda Xg: np.mean([b.predict(Xg, num_threads=threads) for b in models], 0)


def _group_softmax(s, starts, grp):
    gmax = np.maximum.reduceat(s, starts)
    ex = np.exp(np.clip(s - np.repeat(gmax, grp), -30.0, 0.0))
    gsum = np.add.reduceat(ex, starts) + 1e-12
    return ex / np.repeat(gsum, grp)


def _partition_towers(X_std, y3, grp):
    """Partition features into outgoing-deck (A) and incoming-deck (B) towers using within-group correlation with y3."""
    starts = np.empty(len(grp), dtype=np.int64)
    starts[0] = 0
    if len(grp) > 1:
        starts[1:] = np.cumsum(grp[:-1])
    g_inv = 1.0 / np.maximum(grp, 1)
    x_mean = np.add.reduceat(X_std, starts, axis=0) * g_inv[:, None]
    xc = X_std - np.repeat(x_mean, grp, axis=0)
    y0 = y3[:, 0].astype(np.float32)
    y1 = y3[:, 1].astype(np.float32)
    y0c = y0 - np.repeat(np.add.reduceat(y0, starts) * g_inv, grp)
    y1c = y1 - np.repeat(np.add.reduceat(y1, starts) * g_inv, grp)
    x_sd = np.sqrt(np.mean(xc * xc, axis=0)) + 1e-8
    y0_sd = float(np.sqrt(np.mean(y0c * y0c))) + 1e-8
    y1_sd = float(np.sqrt(np.mean(y1c * y1c))) + 1e-8
    c0 = np.abs(np.mean(xc * y0c[:, None], axis=0) / (x_sd * y0_sd))
    c1 = np.abs(np.mean(xc * y1c[:, None], axis=0) / (x_sd * y1_sd))
    D = X_std.shape[1]
    ctx = x_sd < 1e-3
    idx_a = np.where((c0 >= c1) | ctx)[0]
    idx_b = np.where((c1 > c0) | ctx)[0]
    if len(idx_a) < 4 or len(idx_b) < 4:
        mid = D // 2
        idx_a = np.arange(0, mid, dtype=np.int64)
        idx_b = np.arange(mid, D, dtype=np.int64)
    return idx_a, idx_b


def _fit_one_two_tower(X_std, y, grp, gw, idx_a, idx_b, cfg, seed):
    rng = np.random.default_rng(seed)
    G = len(grp)
    starts_all = np.empty(G, dtype=np.int64)
    starts_all[0] = 0
    if G > 1:
        starts_all[1:] = np.cumsum(grp[:-1])
    sub_g = np.sort(rng.choice(G, size=max(2, int(0.8 * G)), replace=False))
    row_idx = np.concatenate([np.arange(starts_all[g], starts_all[g] + grp[g], dtype=np.int64) for g in sub_g])
    grp_s = grp[sub_g]
    gw_s = gw[sub_g].astype(np.float32)
    gw_s = gw_s / (float(np.sum(gw_s)) + 1e-8)
    starts = np.empty(len(grp_s), dtype=np.int64)
    starts[0] = 0
    if len(grp_s) > 1:
        starts[1:] = np.cumsum(grp_s[:-1])

    Xall = X_std[row_idx]
    Xa = Xall[:, idx_a]
    Xb = Xall[:, idx_b]
    ys = y[row_idx].astype(np.float32)
    tau = float(cfg.get('nn_tau', 3.0))
    p_tgt = _group_softmax(ys / tau, starts, grp_s).astype(np.float32)
    w_row = np.repeat(gw_s, grp_s).astype(np.float32)

    Da, Db, D = Xa.shape[1], Xb.shape[1], Xall.shape[1]
    H = int(cfg.get('nn_h', 32))
    d = int(cfg.get('nn_d', 16))
    scale = np.float32(1.0 / np.sqrt(d))

    params = {
        'Wa1': (rng.standard_normal((Da, H)) * np.sqrt(2.0 / Da)).astype(np.float32),
        'ba1': np.zeros(H, dtype=np.float32),
        'Wa2': (rng.standard_normal((H, d)) * np.sqrt(1.0 / H)).astype(np.float32),
        'ba2': np.zeros(d, dtype=np.float32),
        'Wb1': (rng.standard_normal((Db, H)) * np.sqrt(2.0 / Db)).astype(np.float32),
        'bb1': np.zeros(H, dtype=np.float32),
        'Wb2': (rng.standard_normal((H, d)) * np.sqrt(1.0 / H)).astype(np.float32),
        'bb2': np.zeros(d, dtype=np.float32),
        'wu': np.zeros(d, dtype=np.float32),
        'wv': np.zeros(d, dtype=np.float32),
        'wlin': np.zeros(D, dtype=np.float32),
    }
    m_opt = {k: np.zeros_like(v) for k, v in params.items()}
    v_opt = {k: np.zeros_like(v) for k, v in params.items()}

    epochs = int(cfg.get('nn_epochs', 80))
    lr0 = float(cfg.get('nn_lr', 0.015))
    wd = 1e-3
    b1, b2, eps = 0.9, 0.999, 1e-8

    for ep in range(1, epochs + 1):
        za1 = Xa @ params['Wa1'] + params['ba1']
        sa1 = 1.0 / (1.0 + np.exp(-np.clip(za1, -15.0, 15.0)))
        ha1 = za1 * sa1
        u = ha1 @ params['Wa2'] + params['ba2']

        zb1 = Xb @ params['Wb1'] + params['bb1']
        sb1 = 1.0 / (1.0 + np.exp(-np.clip(zb1, -15.0, 15.0)))
        hb1 = zb1 * sb1
        v = hb1 @ params['Wb2'] + params['bb2']

        s = np.sum(u * v, axis=1) * scale + u @ params['wu'] + v @ params['wv'] + Xall @ params['wlin']
        q = _group_softmax(s, starts, grp_s)
        ds = w_row * (q - p_tgt)

        grads = {}
        grads['wlin'] = Xall.T @ ds
        grads['wu'] = u.T @ ds
        grads['wv'] = v.T @ ds
        du = (ds[:, None] * v) * scale + ds[:, None] * params['wu'][None, :]
        dv = (ds[:, None] * u) * scale + ds[:, None] * params['wv'][None, :]

        grads['Wa2'] = ha1.T @ du
        grads['ba2'] = np.sum(du, axis=0)
        dha1 = du @ params['Wa2'].T
        dza1 = dha1 * (sa1 * (1.0 + za1 * (1.0 - sa1)))
        grads['Wa1'] = Xa.T @ dza1
        grads['ba1'] = np.sum(dza1, axis=0)

        grads['Wb2'] = hb1.T @ dv
        grads['bb2'] = np.sum(dv, axis=0)
        dhb1 = dv @ params['Wb2'].T
        dzb1 = dhb1 * (sb1 * (1.0 + zb1 * (1.0 - sb1)))
        grads['Wb1'] = Xb.T @ dzb1
        grads['bb1'] = np.sum(dzb1, axis=0)

        lr = lr0 * (0.1 + 0.9 * 0.5 * (1.0 + np.cos(np.pi * (ep - 1) / max(epochs, 1))))
        bc1 = 1.0 - b1 ** ep
        bc2 = 1.0 - b2 ** ep
        for k, p in params.items():
            g = grads[k]
            if k.startswith('W') or k.startswith('w'):
                p -= lr * wd * p
            m_opt[k] = b1 * m_opt[k] + (1.0 - b1) * g
            v_opt[k] = b2 * v_opt[k] + (1.0 - b2) * (g * g)
            p -= lr * (m_opt[k] / bc1) / (np.sqrt(v_opt[k] / bc2) + eps)

    return params


def _pred_two_tower(X_std, idx_a, idx_b, models):
    Xa = X_std[:, idx_a]
    Xb = X_std[:, idx_b]
    out = np.zeros(len(X_std), dtype=np.float64)
    for p in models:
        d = p['Wa2'].shape[1]
        scale = np.float32(1.0 / np.sqrt(d))
        za1 = Xa @ p['Wa1'] + p['ba1']
        ha1 = za1 / (1.0 + np.exp(-np.clip(za1, -15.0, 15.0)))
        u = ha1 @ p['Wa2'] + p['ba2']
        zb1 = Xb @ p['Wb1'] + p['bb1']
        hb1 = zb1 / (1.0 + np.exp(-np.clip(zb1, -15.0, 15.0)))
        v = hb1 @ p['Wb2'] + p['bb2']
        out += np.sum(u * v, axis=1) * scale + u @ p['wu'] + v @ p['wv'] + X_std @ p['wlin']
    return out / max(len(models), 1)


def _dj_folds(djs, n_folds, seed):
    uniq, counts = np.unique(djs, return_counts=True)
    rng = np.random.default_rng(seed)
    order = np.argsort(-(counts + rng.uniform(0.0, 0.1, size=len(counts))))
    fold_sizes = np.zeros(n_folds, dtype=np.int64)
    dj_to_fold = {}
    for idx in order:
        f = int(np.argmin(fold_sizes))
        dj_to_fold[uniq[idx]] = f
        fold_sizes[f] += counts[idx]
    return np.array([dj_to_fold[d] for d in djs], dtype=np.int64)


def _crc_calibrate_nn_w(X, X_std, y, y3, grp, sw, gw, djs, idx_a, idx_b, cfg, seed, threads):
    n_folds = int(cfg.get('crc_nn_folds', 3))
    folds = _dj_folds(djs, n_folds, seed + 53)
    starts = np.empty(len(grp), dtype=np.int64)
    starts[0] = 0
    if len(grp) > 1:
        starts[1:] = np.cumsum(grp[:-1])

    s_lgb_oof = np.zeros(len(y), dtype=np.float64)
    s_tt_oof = np.zeros(len(y), dtype=np.float64)
    cal_cfg = dict(cfg)
    cal_cfg['k'] = max(4, int(cfg['k']) // 3)
    nn_k_cal = max(1, int(cfg.get('nn_k', 3)) // 2)

    for f in range(n_folds):
        tr_g = np.where(folds != f)[0]
        va_g = np.where(folds == f)[0]
        if len(va_g) == 0 or len(tr_g) < 10: continue
        tr_rows = np.concatenate([np.arange(starts[g], starts[g] + grp[g], dtype=np.int64) for g in tr_g])
        va_rows = np.concatenate([np.arange(starts[g], starts[g] + grp[g], dtype=np.int64) for g in va_g])
        lgb_f = lambdamart(X[tr_rows], y[tr_rows], grp[tr_g], sw[tr_rows], cal_cfg, seed + 17 * (f + 1), threads)
        nn_f = [_fit_one_two_tower(X_std[tr_rows], y[tr_rows], grp[tr_g], gw[tr_g], idx_a, idx_b, cfg, seed * 100 + f * 10 + i)
                for i in range(nn_k_cal)]
        std_l = max(float(np.std(lgb_f(X[tr_rows]))), 1e-6)
        std_t = max(float(np.std(_pred_two_tower(X_std[tr_rows], idx_a, idx_b, nn_f))), 1e-6)
        s_lgb_oof[va_rows] = lgb_f(X[va_rows]) / std_l
        s_tt_oof[va_rows] = _pred_two_tower(X_std[va_rows], idx_a, idx_b, nn_f) / std_t

    grid = np.linspace(0.0, 0.6, 25)
    uniq_djs = np.unique(djs)
    M = len(uniq_djs)
    dj_masks = [djs == d for d in uniq_djs]
    B = 0.5
    eps_harm = float(cfg.get('crc_nn_eps', 0.03))

    def group_regret(scores):
        reg = np.zeros(len(grp), dtype=np.float64)
        for g in range(len(grp)):
            st = starts[g]; en = st + grp[g]
            yg = y[st:en]
            ymax = float(np.max(yg))
            if ymax <= 0: continue
            top = int(np.argmax(scores[st:en]))
            reg[g] = (ymax - float(yg[top])) / ymax
        return reg

    r0 = group_regret(s_lgb_oof)
    harm_mat = np.zeros((M, len(grid)), dtype=np.float64)
    mean_regs = np.zeros(len(grid), dtype=np.float64)
    for gi, w in enumerate(grid):
        rg = group_regret((1.0 - w) * s_lgb_oof + w * s_tt_oof)
        mean_regs[gi] = float(np.sum(gw * rg) / np.sum(gw))
        for di, dm in enumerate(dj_masks):
            h = float(np.mean(rg[dm] - r0[dm]))
            harm_mat[di, gi] = np.fmin(max(h, 0.0), B)

    L_mon = np.maximum.accumulate(harm_mat, axis=1)
    crc_risk = (np.sum(L_mon, axis=0) + B) / float(M + 1)
    safe = np.where(crc_risk <= eps_harm)[0]
    if len(safe) == 0:
        return float(grid[0])
    return float(grid[safe[int(np.argmin(mean_regs[safe]))]])


def two_tower_lambdamart(X, y, y3, grp, sw, cfg, seed, threads, djs=None):
    lgb_pred = lambdamart(X, y, grp, sw, cfg, seed, threads)
    nn_w = float(cfg.get('nn_w', 0.25))
    if nn_w <= 0:
        return lgb_pred

    med = np.nanmedian(X, axis=0)
    med = np.where(np.isfinite(med), med, 0.0)
    X_imp = np.where(np.isfinite(X), X, med[None, :])
    mu = np.mean(X_imp, axis=0)
    sd = np.std(X_imp, axis=0) + 1e-6
    X_std = np.clip((X_imp - mu[None, :]) / sd[None, :], -5.0, 5.0).astype(np.float32)

    idx_a, idx_b = _partition_towers(X_std, y3, grp)
    starts = np.empty(len(grp), dtype=np.int64)
    starts[0] = 0
    if len(grp) > 1:
        starts[1:] = np.cumsum(grp[:-1])
    gw = sw[starts]

    if djs is not None and bool(cfg.get('crc_nn', 1)) and len(np.unique(djs)) >= 6:
        nn_w = _crc_calibrate_nn_w(X, X_std, y, y3, grp, sw, gw, djs, idx_a, idx_b, cfg, seed, threads)
        if nn_w <= 0.0:
            return lgb_pred

    nn_k = int(cfg.get('nn_k', 3))
    nn_models = [_fit_one_two_tower(X_std, y, grp, gw, idx_a, idx_b, cfg, seed * 100 + i) for i in range(nn_k)]

    s_lgb_tr = lgb_pred(X)
    s_tt_tr = _pred_two_tower(X_std, idx_a, idx_b, nn_models)
    std_lgb = max(float(np.std(s_lgb_tr)), 1e-6)
    std_tt = max(float(np.std(s_tt_tr)), 1e-6)

    def pred(Xg):
        Xg_imp = np.where(np.isfinite(Xg), Xg, med[None, :])
        Xg_std = np.clip((Xg_imp - mu[None, :]) / sd[None, :], -5.0, 5.0).astype(np.float32)
        return (1.0 - nn_w) * (lgb_pred(Xg) / std_lgb) + nn_w * (_pred_two_tower(Xg_std, idx_a, idx_b, nn_models) / std_tt)

    return pred

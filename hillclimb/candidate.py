"""EDITABLE (the only file in the fence). Learns from pro blends only: the grader hands in TRAIN arrays.
fit_placement -> scores (exit, cue, length) candidate rows per pair; fit_curves -> 32 per-deck fader + low/mid/high EQ
curve params per pair. Baseline = the live joint_pack_v24lb_pro recipe (LambdaMART, length- and DJ-balanced) + the
BAND_EQ v4 behaviour (per-length-class pro medians: curves depend on blend length only, not on the pair)."""
import numpy as np

# CONFIG-BEGIN
CONFIG = {'curve': {'len_edges': [11.5, 23.5]},
          'place': {'colsample': 0.7, 'dj_pow': 0.5, 'k': 32, 'l2': 5.0, 'leaves': 7, 'len_bal': 1, 'len_w': 4.0, 'lr': 0.05,
                    'mcs': 100, 'nest': 150, 'subsample': 0.7}}
# CONFIG-END


def fit_placement(X, y3, grp, gw, info, cfg, seed, threads):
    import lightgbm as lgb
    c = cfg['place']
    djs = info['dj']; n = {}
    for d in djs: n[d] = n.get(d, 0) + 1
    w = gw * np.array([n[d] ** -c['dj_pow'] for d in djs]); w = w / w.mean()
    lw = np.full(len(grp), c['len_w'])
    if c['len_bal']:   # rarer pro length classes earn a larger whole-number grade (JOINT_LEN_BAL)
        cls = np.digitize(info['pro_len'], [11.5, 23.5]); share = np.array([w[cls == k].sum() for k in range(3)]); share /= share.sum()
        lw = np.rint(c['len_w'] / (3 * share[cls]))
    y = np.rint(y3[:, 0] + y3[:, 1] + np.repeat(lw, grp) * y3[:, 2]).clip(0, 31)
    keep = w > 0; idx = np.repeat(keep, grp); sw = np.repeat(w[keep], grp[keep])
    models = []
    for i in range(c['k']):
        m = lgb.LGBMRanker(objective='lambdarank', n_estimators=c['nest'], num_leaves=c['leaves'], learning_rate=c['lr'],
                           min_child_samples=c['mcs'], reg_lambda=c['l2'], subsample=c['subsample'], subsample_freq=1,
                           colsample_bytree=c['colsample'], random_state=seed * 1000 + i, verbose=-1, n_jobs=threads,
                           label_gain=list(range(32)))
        m.fit(X[idx], y[idx], group=grp[keep], sample_weight=sw)
        models.append(m.booster_)
    return lambda Xg: np.mean([b.predict(Xg, num_threads=threads) for b in models], axis=0)


def fit_curves(X, V, info, cfg, seed, threads):
    edges = cfg['curve']['len_edges']
    cls = np.digitize(info['blend_bars'], edges); glob = np.nanmedian(V, 0)
    med = [np.where(np.isnan(m), glob, m) for m in (np.nanmedian(V[cls == k], 0) if (cls == k).any() else glob for k in range(len(edges) + 1))]
    return lambda Xe, Le: np.array([med[k] for k in np.digitize(Le, edges)])

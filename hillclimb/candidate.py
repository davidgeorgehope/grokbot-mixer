"""EDITABLE (fenced with train_lib/). Learns from pro blends only: the grader hands in TRAIN arrays.
fit_placement scores (exit, cue, length) candidates; fit_curves returns 32 per-deck fader + low/mid/high EQ params.
Baseline = joint_pack_v24lb_pro recipe + BAND_EQ v4 length medians. Training HOW is fair game: swap families in
train_lib/, change objectives, weighting, joint vs separate curves. Features: the frozen export (59 place feats,
33 curve feats); new eval-side features (audio embeddings) need a re-freeze, i.e. a new run."""
import numpy as np
from train_lib import rank, curves

# CONFIG-BEGIN
CONFIG = {'curve': {'family': 'length_medians', 'len_edges': [11.5, 23.5], 'nest': 80, 'leaves': 15, 'mcs': 40, 'lr': 0.05},
          'place': {'colsample': 0.7, 'dj_pow': 0.5, 'k': 32, 'l2': 5.0, 'leaves': 7,
                    'len_bal': 1, 'len_w': 4.0, 'lr': 0.05, 'mcs': 100, 'nest': 150, 'subsample': 0.7,
                    'n_rank': 24}}
# CONFIG-END


def _query_labels(raw, grp):
    y = np.empty(len(raw), dtype=np.float64)
    i = 0
    for gsz in grp:
        g = int(gsz)
        sl = raw[i:i + g]
        lo = sl.min()
        hi = sl.max()
        if hi <= lo:
            y[i:i + g] = 0.0
        else:
            y[i:i + g] = np.rint((sl - lo) / (hi - lo) * 31.0)
        i += g
    return y.clip(0, 31)


def fit_placement(X, y3, grp, gw, info, cfg, seed, threads):
    c = cfg['place']; djs = info['dj']; n = {}
    for d in djs: n[d] = n.get(d, 0) + 1
    w = gw * np.array([n[d] ** -c['dj_pow'] for d in djs]); w = w / w.mean()
    lw = np.full(len(grp), c['len_w'])
    if c['len_bal']:
        cls = np.digitize(info['pro_len'], [11.5, 23.5]); share = np.array([w[cls == k].sum() for k in range(3)]); share /= share.sum()
        lw = np.rint(c['len_w'] / (3 * share[cls]))
    raw = y3[:, 0] + y3[:, 1] + np.repeat(lw, grp) * y3[:, 2]
    y = _query_labels(raw, grp)
    keep = w > 0; idx = np.repeat(keep, grp); sw = np.repeat(w[keep], grp[keep])
    return rank.lambdamart(X[idx], y[idx], grp[keep], sw, c, seed, threads)


def fit_curves(X, V, info, cfg, seed, threads):
    c = cfg['curve']; fam = c.get('family', 'length_medians')
    if fam == 'per_pair_gbm': return curves.per_pair_gbm(X, V, info['blend_bars'], c, seed, threads)
    return curves.length_medians(V, info['blend_bars'], c['len_edges'])

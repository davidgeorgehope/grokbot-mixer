"""EDITABLE (fenced with train_lib/). Learns from pro blends only: the grader hands in TRAIN arrays.
fit_placement scores (exit, cue, length) candidates; fit_curves returns 32 per-deck fader + low/mid/high EQ params.
Baseline = joint_pack_v24lb_pro recipe + BAND_EQ v4 length medians. Training HOW is fair game: swap families in
train_lib/, change objectives, weighting, joint vs separate curves. Features: the frozen export (59 place feats,
33 curve feats); new eval-side features (audio embeddings) need a re-freeze, i.e. a new run."""
import numpy as np
from train_lib import rank, curves

# CONFIG-BEGIN
CONFIG = {'curve': {'family': 'soft_dtw_proto', 'len_edges': [11.5, 23.5], 'n_proto': 3, 'gamma': 0.5,
                    'alpha': 0.45, 'beta': 0.2, 'dj_pow': 0.5, 'nest': 35, 'leaves': 7, 'mcs': 50, 'lr': 0.04, 'l2': 12.0,
                    'crc': 1, 'crc_folds': 5, 'crc_eps': 0.04},
          'place': {'colsample': 0.7, 'dj_pow': 0.5, 'k': 24, 'l2': 5.0, 'leaves': 7,
                    'len_bal': 1, 'len_w': 4.0, 'lr': 0.05, 'mcs': 100, 'nest': 150, 'subsample': 0.7,
                    'nn_w': 0.25, 'nn_k': 3, 'nn_h': 32, 'nn_d': 16, 'nn_epochs': 80, 'nn_lr': 0.015, 'nn_tau': 3.0,
                    'crc_nn': 1, 'crc_nn_folds': 3, 'crc_nn_eps': 0.03}}
# CONFIG-END


def fit_placement(X, y3, grp, gw, info, cfg, seed, threads):
    c = cfg['place']; djs = info['dj']; n = {}
    for d in djs: n[d] = n.get(d, 0) + 1
    w = gw * np.array([n[d] ** -c['dj_pow'] for d in djs]); w = w / w.mean()
    lw = np.full(len(grp), c['len_w'])
    if c['len_bal']:
        cls = np.digitize(info['pro_len'], [11.5, 23.5]); share = np.array([w[cls == k].sum() for k in range(3)]); share /= share.sum()
        lw = np.rint(c['len_w'] / (3 * share[cls]))
    y = np.rint(y3[:, 0] + y3[:, 1] + np.repeat(lw, grp) * y3[:, 2]).clip(0, 31)
    keep = w > 0; idx = np.repeat(keep, grp); sw = np.repeat(w[keep], grp[keep])
    djs_keep = np.asarray(djs)[keep]
    return rank.two_tower_lambdamart(X[idx], y[idx], y3[idx], grp[keep], sw, c, seed, threads, djs=djs_keep)


def fit_curves(X, V, info, cfg, seed, threads):
    c = cfg['curve']; fam = c.get('family', 'length_medians')
    if fam == 'soft_dtw_proto': return curves.soft_dtw_proto(X, V, info, c, seed, threads)
    if fam == 'per_pair_gbm': return curves.per_pair_gbm(X, V, info['blend_bars'], c, seed, threads)
    return curves.length_medians(V, info['blend_bars'], c['len_edges'])

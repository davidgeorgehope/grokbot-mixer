"""Read-only helpers for the DJ-49 budget study. Imports the LOCKED grader as a library; never writes to hillclimb/."""
import os, sys, time, json, importlib.util
import numpy as np
HC = '/workspace/mixes/hillclimb'
sys.path.insert(0, HC); sys.path.insert(0, '/workspace/mixes/protrans')
import grader
mixkey = grader.mixkey

def load_train():
    D = grader.load('heldout')           # heldout pairs are loaded by the grader but this study only reads D['tr'] (train split) for loss curves
    z, off, X, tr, meta = D['z'], D['off'], D['X'], D['tr'], D['meta']
    Xtr = np.vstack([X[off[g]:off[g + 1]] for g in tr]).astype(np.float32)
    y3 = np.vstack([z['yparts'][off[g]:off[g + 1]] for g in tr])
    grp = np.array([off[g + 1] - off[g] for g in tr]); gw = z['gw'][tr]
    info = dict(dj=[str(z['djs'][g]) for g in tr], pro_len=np.array([float(meta[g]['pro'][2] or 16) for g in tr]))
    mixes = [mixkey(meta[g]['id']) for g in tr]
    return D, Xtr, y3, grp, gw, info, mixes

def labels_weights(y3, grp, gw, info, c):
    """Exactly the base candidate.fit_placement preprocessing."""
    djs = info['dj']; n = {}
    for d in djs: n[d] = n.get(d, 0) + 1
    w = gw * np.array([n[d] ** -c['dj_pow'] for d in djs]); w = w / w.mean()
    lw = np.full(len(grp), c['len_w'])
    if c['len_bal']:
        cls = np.digitize(info['pro_len'], [11.5, 23.5]); share = np.array([w[cls == k].sum() for k in range(3)]); share /= share.sum()
        lw = np.rint(c['len_w'] / (3 * share[cls]))
    y = np.rint(y3[:, 0] + y3[:, 1] + np.repeat(lw, grp) * y3[:, 2]).clip(0, 31)
    return y, w

def load_cand(path):
    sys.path.insert(0, os.path.dirname(path))
    spec = importlib.util.spec_from_file_location('cand_' + os.path.basename(os.path.dirname(path)), path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m

#!/usr/bin/env python3
"""LOCKED grader (hashed by runner.py; any change => no keeps). ONE number: PRO SIMILARITY on the frozen held-out set.

Each held-out pair is scored against ITS OWN pro blend:
  d_place = (min(|exit - pro_exit|, 64) + min(|cue - pro_cue|, 64)) / 16 + |log2(len / pro_len)|      [joint rows]
            exit = where the blend starts in the outgoing track (bars), cue = where it lands in the incoming track
  d_curve = mean over the 32 observed curve params of clip(|pred - pro| / sd_train, 0, 3)            [band rows]
            params = per deck (out, in): fader hold/centre/width + low/mid/high EQ start/end dB, centre, width
            + bass swap vs fader cross + bars both basses full
  d_pair  = d_place + d_curve when the pair has both; 2 x the one it has otherwise
  sim_pair = 100 / (1 + d_pair)        PRO SIMILARITY = mean sim_pair over held-out pairs (100 = identical to the pro)
Secondary (reported, not the target): far rate = exit or cue >16 bars from the pro, or 8 vs 32 bars.
fit_curves gets the pro blend length of each pair (curves are conditioned on length; length itself is scored in d_place).
Training only ever sees split 'train' (pro blends, guarded by protrans/pro_only.py). 'fresh' is only readable once
results/FINAL exists (written by runner.py at the 48h stop)."""
import json, os, sys, math, collections
import numpy as np
HC = os.path.dirname(os.path.abspath(__file__)); M = os.path.dirname(HC)
sys.path.insert(0, os.path.join(M, 'protrans'))
import pro_only as PO
mixkey = lambda i: i.rsplit('__', 1)[0]
XS_CLASS = lambda x: 0 if x <= 11 else 1 if x <= 23 else 2


def load(which):
    assert which in ('heldout', 'fresh')
    if which == 'fresh' and not os.path.exists(os.path.join(HC, 'results', 'FINAL')):
        raise PermissionError('fresh set is only readable at the final check (results/FINAL missing)')
    sp = json.load(open(os.path.join(HC, 'split.json')))['assign']
    meta = json.load(open(os.path.join(HC, 'data/joint/meta.json')))
    z0 = np.load(os.path.join(HC, 'data/joint/feats.npz'), allow_pickle=False)
    z = {k: z0[k] for k in z0.files if k != 'X'}
    X = np.load(os.path.join(HC, 'data/joint/X32.npy'), mmap_mode='r')
    off = np.concatenate([[0], np.cumsum(z['grp'])])
    side = [sp[mixkey(m['id'])] for m in meta]
    tr = [g for g in range(len(meta)) if side[g] == 'train']
    ev = [g for g in range(len(meta)) if side[g] == which]
    PO.check_sets({z['sets'][g] for g in tr}, 'hillclimb.train', allowed=PO.PRO_TRAIN_SETS)
    PO.check_sets({z['sets'][g] for g in ev}, 'hillclimb.eval', allowed=PO.PRO_EVAL_SETS)
    bpath = os.path.join(HC, 'data/band_rows.json'); PO.forbid_source(bpath, 'hillclimb')
    bd = json.load(open(bpath)); PO.check_rows(bd['rows'], 'hillclimb.band')
    f = lambda a: np.array([[np.nan if v is None else v for v in r[a]] for r in rows_], float)
    rows_ = [r for r in bd['rows'] if sp[r['mix']] == 'train']; btr = dict(X=f('x'), V=f('v'), djs=[r['dj'] for r in rows_], L=np.array([r['blend_bars'] for r in rows_]))
    rows_ = [r for r in bd['rows'] if sp[r['mix']] == which]; bev = dict(X=f('x'), V=f('v'), ids=[r['id'] for r in rows_], djs=[r['dj'] for r in rows_], L=np.array([r['blend_bars'] for r in rows_]))
    return dict(meta=meta, z=z, X=X, off=off, tr=tr, ev=ev, btr=btr, bev=bev, params=bd['params'])


def _triple(t):
    w = t['win']; X = int(w[4]); return w[1] - X + 1, w[3] + 1, X


def d_place(meta_g, j):
    ex, cue, X = _triple(meta_g['T'][j]); pe, pc, pl = meta_g['pro']
    d = (min(abs(ex - pe), 64) + min(abs(cue - pc), 64)) / 16.0
    if pl: d += abs(math.log2(X / min(max(float(pl), 4.0), 64.0)))
    return d


def evaluate(cand, seed, which='heldout', threads=2, D=None):
    D = D or load(which); z, off, X = D['z'], D['off'], D['X']
    tr = D['tr']
    Xtr = np.vstack([X[off[g]:off[g + 1]] for g in tr]).astype(np.float32)
    y3 = np.vstack([z['yparts'][off[g]:off[g + 1]] for g in tr])
    grp = np.array([off[g + 1] - off[g] for g in tr]); gw = z['gw'][tr]
    info = dict(dj=[str(z['djs'][g]) for g in tr], pro_len=np.array([float(D['meta'][g]['pro'][2] or 16) for g in tr]))
    pl = cand.fit_placement(Xtr, y3, grp, gw, info, cand.CONFIG, seed, threads)
    del Xtr
    per = {}; picks = collections.Counter(); pros = collections.Counter()
    for g in D['ev']:
        m = D['meta'][g]; S = np.asarray(pl(np.asarray(X[off[g]:off[g + 1]], np.float32))); j = int(np.argmax(S))
        ex, cue, Xl = _triple(m['T'][j]); pe, pc, plen = m['pro']
        far = abs(ex - pe) > 16 or abs(cue - pc) > 16 or (plen is not None and abs(XS_CLASS(Xl) - XS_CLASS(float(plen))) == 2)
        per[m['id']] = dict(dj=m['dj'], mix=mixkey(m['id']), place=d_place(m, j), place_default=d_place(m, 0), far=bool(far))
        picks[XS_CLASS(_triple(m['T'][j])[2])] += 1
        if m['pro'][2]: pros[XS_CLASS(float(m['pro'][2]))] += 1
    bt, be = D['btr'], D['bev']
    cv = cand.fit_curves(bt['X'], bt['V'], dict(dj=bt['djs'], blend_bars=bt['L']), cand.CONFIG, seed, threads)
    P = np.asarray(cv(be['X'], be['L']), float); sd = np.nanstd(bt['V'], 0) + 1e-6; med = np.nanmedian(bt['V'], 0)
    assert P.shape == be['V'].shape, 'fit_curves must return one 32-param row per pair'
    for i, pid in enumerate(be['ids']):
        o = ~np.isnan(be['V'][i])
        if not o.any(): continue
        e = float(np.mean(np.clip(np.abs(np.nan_to_num(P[i][o], nan=1e6) - be['V'][i][o]) / sd[o], 0, 3)))
        e0 = float(np.mean(np.clip(np.abs(med[o] - be['V'][i][o]) / sd[o], 0, 3)))
        r = per.setdefault(pid, dict(dj=be['djs'][i], mix=mixkey(pid))); r['curve'] = e; r['curve_default'] = e0
    for r in per.values():
        for k, dk in (('d', ''), ('d_default', '_default')):
            a, b = r.get('place' + dk), r.get('curve' + dk)
            r[k] = (a + b) if (a is not None and b is not None) else 2 * (a if a is not None else b)
        r['sim'] = 100.0 / (1 + r['d']); r['sim_default'] = 100.0 / (1 + r['d_default'])
    sims = [r['sim'] for r in per.values()]
    pv = np.nanstd(P, 0); ev_sd = np.nanstd(be['V'], 0)
    tot = sum(pros.values()) or 1; tp = sum(picks.values()) or 1
    return dict(which=which, seed=seed, sim=float(np.mean(sims)), n=len(sims), per=per,
                place=float(np.mean([r['place'] for r in per.values() if 'place' in r])),
                far=float(np.mean([r['far'] for r in per.values() if 'far' in r])),
                curve=float(np.mean([r['curve'] for r in per.values() if 'curve' in r])),
                len_tvd=0.5 * sum(abs(picks[c] / tp - pros[c] / tot) for c in range(3)),
                curve_spread=float(np.nanmean(pv / (ev_sd + 1e-6))), len_mix={str(k): v for k, v in picks.items()})

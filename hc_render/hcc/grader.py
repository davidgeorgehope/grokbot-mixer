#!/usr/bin/env python3
"""LOCKED grader (hashed by runner.py; any change => no keeps). ONE number: PRO SIMILARITY on the frozen held-out set.

Each held-out pair is scored against ITS OWN pro blend:
  d_place = (min(|exit - pro_exit|, 64) + min(|cue - pro_cue|, 64)) / 16 + |log2(len / pro_len)|      [joint rows]
  pro_exit / pro_cue = deck positions at the pro's measured incoming entry (blend start), see target_fix.py (#80).
            exit = where the blend starts in the outgoing track (bars), cue = where it lands in the incoming track
  d_curve = mean over the 32 observed curve params of clip(|pred - pro| / sd_train, 0, 3)            [band rows]
            params = per deck (out, in): fader hold/centre/width + low/mid/high EQ start/end dB, centre, width
            + bass swap vs fader cross + bars both basses full
  d_pair  = d_place + d_curve when the pair has both; 2 x the one it has otherwise
  sim_pair = 100 / (1 + d_pair)        PRO SIMILARITY = mean sim_pair over held-out pairs (100 = identical to the pro)
AUDIO OVERLAY (added 2026-12-05, RELOCK): we also play our blend over the pair's real source audio and lay it on the pro's
real mix audio (overlay.py: same entry time, our exit/cue/length + our fader and low/mid/high knob lanes, per-bar band
power and 32-bin log-mel). d_ovl = (d_band / S_BAND + d_mel / S_MEL) / 2.
TARGET:  d = (d_param / S_PARAM + d_ovl) / 2 when the pair has overlay audio, else d_param / S_PARAM;  sim = 100 / (1 + d).
  d_param = the d_pair above. S_* = the across-pair spread (sd) of each term for the frozen baseline (7f7db302c5, seed 1),
  measured once and fixed here, so the param side and the audio side carry equal weight.
Secondary (reported, not the target): far rate = exit or cue >16 bars from the pro, or 8 vs 32 bars.
fit_curves gets the pro blend length of each pair (curves are conditioned on length; length itself is scored in d_place).
Training only ever sees split 'train' (pro blends, guarded by protrans/pro_only.py). 'fresh' is only readable once
results/FINAL exists (written by runner.py at the 48h stop)."""
import json, os, sys, math, collections
import numpy as np
HC = os.path.dirname(os.path.abspath(__file__)); M = os.path.dirname(HC)
sys.path.insert(0, os.path.join(M, 'protrans'))
import pro_only as PO
import overlay as OV
import render_checks as RC
RC_W = 2.0   # score points deducted per unit of render-check penalty above the pros' own level (render_checks.py)
RCAL = json.load(open(os.path.join(HC, 'data', 'render_calib.json')))   # locked fixture: pro pass rates / mean penalties per check (calibrate_render_checks.py)
S_PARAM, S_BAND, S_MEL = 4.4097, 6.023, 4.783  # FIXED at the 2026-12-05 #80 relock: sd across held-out pairs of the baseline's d_param, d_band, d_mel (seed 1)
OVL_DIR = os.path.join(HC, 'data', 'overlay')   # locked (held-out); the fresh set's overlay audio lives in data/overlay_fresh, read only at FINAL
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
    od = OVL_DIR if which == 'heldout' else os.path.join(HC, 'data', 'overlay_fresh')
    ovl = {k: v for k, v in OV.load(od).items() if sp[mixkey(k)] == which} if os.path.exists(os.path.join(od, 'pairs.json')) else {}
    return dict(meta=meta, z=z, X=X, off=off, tr=tr, ev=ev, btr=btr, bev=bev, params=bd['params'], ovl=ovl)


def _triple(t):
    w = t['win']; X = int(w[4]); return w[1] - X + 1, w[3] + 1, X


def d_place(meta_g, j):
    ex, cue, X = _triple(meta_g['T'][j]); pe, pc, pl = meta_g['pro']
    d = (min(abs(ex - pe), 64) + min(abs(cue - pc), 64)) / 16.0
    if pl: d += abs(math.log2(X / min(max(float(pl), 4.0), 64.0)))
    return d


def render_check_penalty(ov):
    """RENDER CHECKS (continuous): each check's violation size / its natural step, capped at 3 (render_checks.pen), per pair on OUR curves (clipped to the pro p5..p95
    like the engine) at OUR placement. A check only costs when our set-mean penalty exceeds the pros' own (RCAL, measured on pro curves): f_c = max(0, 1 - pro_pen_c / our_pen_c),
    pair cost = RC_W x sum_c f_c x pen_c, subtracted from that pair's sim. A candidate that matches the pros' rates loses ~0."""
    rows = [r for r in ov if 'rcpen' in r]
    if not rows: return dict(pen=0.0, per={})
    V = {c: float(np.mean([r['rcpen'][c] for r in rows])) for c in RC.CHECKS}
    f = {c: max(0.0, 1 - RCAL['checks'][c]['pro_pen'] / V[c]) if V[c] > 0 else 0.0 for c in RC.CHECKS}
    for r in rows:
        r['rc_cost'] = RC_W * sum(f[c] * r['rcpen'][c] for c in RC.CHECKS); r['sim_pre_rc'] = r['sim']; r['sim'] = r['sim'] - r['rc_cost']
    return dict(pen=float(np.mean([r['rc_cost'] for r in rows])), V=V, f=f, pass_=({c: float(np.mean([r['rc'][c] <= 1e-9 for r in rows])) for c in RC.CHECKS}))


def evaluate(cand, seed, which='heldout', threads=2, D=None):
    D = D or load(which); z, off, X = D['z'], D['off'], D['X']
    tr = D['tr']
    Xtr = np.vstack([X[off[g]:off[g + 1]] for g in tr]).astype(np.float32)
    y3 = np.vstack([z['yparts'][off[g]:off[g + 1]] for g in tr])
    grp = np.array([off[g + 1] - off[g] for g in tr]); gw = z['gw'][tr]
    info = dict(dj=[str(z['djs'][g]) for g in tr], pro_len=np.array([float(D['meta'][g]['pro'][2] or 16) for g in tr]))
    pl = cand.fit_placement(Xtr, y3, grp, gw, info, cand.CONFIG, seed, threads)
    del Xtr
    per = {}; picks = collections.Counter(); pros = collections.Counter(); picks_at = {}
    for g in D['ev']:
        m = D['meta'][g]; S = np.asarray(pl(np.asarray(X[off[g]:off[g + 1]], np.float32))); j = int(np.argmax(S))
        ex, cue, Xl = _triple(m['T'][j]); pe, pc, plen = m['pro']
        picks_at[m['id']] = (float(ex), float(cue), int(Xl), plen)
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
    bL = dict(zip(be['ids'], be['L']))
    for pid, c in D['ovl'].items():   # audio overlay: our placement (pro's for band-only pairs) + our curves, on real audio
        if pid in picks_at: ex, cue, Xl, plen = picks_at[pid]
        elif pid in bL: ex, cue, Xl, plen = c['ob'], c['ib'], int(round(bL[pid])), bL[pid]
        else: continue
        Xl = max(4, int(Xl)); import band_eq_frozen as _BE
        xo = _BE.pair_feats(c['sa'], c['sb'], ex, cue, Xl)[None]
        pr = np.asarray(cv(xo, np.array([float(Xl)])), float)[0]; pr = np.where(np.isfinite(pr), pr, med)
        db, dm = OV.distance(c, OV.render(c, ex, cue, Xl, OV.lanes_db(pr, Xl)), ex, Xl, plen)
        r = per.setdefault(pid, dict(dj=c.get('dj'), mix=mixkey(pid))); r['ovl_band'] = db; r['ovl_mel'] = dm
        r['rc'] = RC.violations(RC.clip_params(pr, RCAL['p5'], RCAL['p95']), Xl, ex, cue, c['A'][0], c['B'][0]); r['rcpen'] = RC.pen(r['rc'])
    for r in per.values():
        for k, dk in (('d_param', ''), ('d_default', '_default')):
            a, b = r.get('place' + dk), r.get('curve' + dk)
            r[k] = (a + b) if (a is not None and b is not None) else 2 * (a if a is not None else b)
        r['sim_param'] = 100.0 / (1 + r['d_param']); r['sim_default'] = 100.0 / (1 + r['d_default'])
        if 'ovl_band' in r: r['d_ovl'] = (r['ovl_band'] / S_BAND + r['ovl_mel'] / S_MEL) / 2 if S_BAND else float('nan')
        dn = r['d_param'] / S_PARAM if S_PARAM else r['d_param']
        r['d'] = (dn + r['d_ovl']) / 2 if 'd_ovl' in r and S_BAND else dn
        r['sim'] = 100.0 / (1 + r['d'])
    ov = [r for r in per.values() if 'ovl_band' in r]; rc = render_check_penalty(ov)
    sims = [r['sim'] for r in per.values()]
    pv = np.nanstd(P, 0); ev_sd = np.nanstd(be['V'], 0)
    tot = sum(pros.values()) or 1; tp = sum(picks.values()) or 1
    return dict(which=which, seed=seed, sim=float(np.mean(sims)), n=len(sims), per=per, n_ovl=len(ov), rc=rc, sim_pre_rc=float(np.mean([r.get('sim_pre_rc', r['sim']) for r in per.values()])),
                sim_param=float(np.mean([r['sim_param'] for r in per.values()])),
                ovl_band=float(np.mean([r['ovl_band'] for r in ov])) if ov else None, ovl_mel=float(np.mean([r['ovl_mel'] for r in ov])) if ov else None,
                place=float(np.mean([r['place'] for r in per.values() if 'place' in r])),
                far=float(np.mean([r['far'] for r in per.values() if 'far' in r])),
                curve=float(np.mean([r['curve'] for r in per.values() if 'curve' in r])),
                len_tvd=0.5 * sum(abs(picks[c] / tp - pros[c] / tot) for c in range(3)),
                curve_spread=float(np.nanmean(pv / (ev_sd + 1e-6))), len_mix={str(k): v for k, v in picks.items()})

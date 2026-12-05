#!/usr/bin/env python3
"""Validate the overlay term BEFORE locking (prints JSON). Variants per held-out pair with overlay audio:
  pro_actual : pro placement + the pro's MEASURED per-bar deck levels (floor of the render approximation)
  pro_param  : pro placement + the pro's own 32 curve params through build_lanes (what a perfect picker would play)
  baseline   : the frozen baseline candidate (placement pick + curves), seed 1
  pro_place_base_curves / base_place_pro... : isolates each half
  random     : a random legal triple from the pair's menu + baseline curves (seeded)
  shuffled   : pro placement + another pair's pro curve params (seeded derangement)
Also: Spearman of per-pair overlay d vs param d for the baseline."""
import json, os, sys, importlib.util, time
import numpy as np
HC = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HC)
import overlay as OV
import grader as G, target_fix as TF
import band_eq_frozen as BE
from scipy.stats import spearmanr


def main():
    cand_path = sys.argv[1]
    spec = importlib.util.spec_from_file_location('cand', cand_path); C = importlib.util.module_from_spec(spec)
    sys.path.insert(0, os.path.dirname(cand_path)); spec.loader.exec_module(C)
    t = time.time(); D = G.load('heldout'); tl = time.time() - t
    t = time.time(); R = G.evaluate(C, 1, 'heldout', 2, D); te = time.time() - t
    # refit to get the curve fn for variants (same seed => same model)
    bt, be = D['btr'], D['bev']
    cv = C.fit_curves(bt['X'], bt['V'], dict(dj=bt['djs'], blend_bars=bt['L']), C.CONFIG, 1, 2)
    med = np.nanmedian(bt['V'], 0); bV = dict(zip(be['ids'], be['V'])); bL = dict(zip(be['ids'], be['L']))
    jm = {m['id']: m for m in D['meta']}
    rng = np.random.default_rng(20261205)
    ids = sorted(D['ovl']); proV = [bV[i] for i in ids if i in bV]
    PJ = json.load(open(os.path.join(HC, 'data', 'overlay', 'pairs.json')))
    res = {k: [] for k in ('pro_actual', 'pro_param', 'baseline', 'pro_place_base_curves', 'random', 'shuffled', 'pro_target_place_pro_curves', 'pro_listed_place_pro_curves')}
    pairs_param, pairs_ovl = [], []
    def curves(ex, cue, X, c):
        pr = np.asarray(cv(BE.pair_feats(c['sa'], c['sb'], ex, cue, X)[None], np.array([float(X)])), float)[0]
        return np.where(np.isfinite(pr), pr, med)
    for pid in ids:
        c = D['ovl'][pid]; m = jm.get(pid)
        pX = (m['pro'][2] if m and m['pro'][2] else bL.get(pid)) or 16; pXi = max(4, int(round(pX)))
        pe, pc = c['ob'], c['ib']
        res['pro_actual'].append(OV.distance(c, OV.render(c, pe, pc, pXi, 'actual'), pe, pXi, pX))
        # perfect picker: window centred on the pro's own fader cross, the pro's own 32 params
        sh = ((c['xc'] if c['xc'] is not None else c['je']) - pXi / 2) - c['je']; qe, qc = pe + sh, pc + sh
        pv = np.where(np.isfinite(bV[pid]), bV[pid], med) if pid in bV else curves(qe, qc, pXi, c)
        res['pro_param'].append(OV.distance(c, OV.render(c, qe, qc, pXi, OV.lanes_db(pv, pXi)), qe, pXi, pX))
        res['pro_listed_place_pro_curves'].append(OV.distance(c, OV.render(c, pe, pc, pXi, OV.lanes_db(pv, pXi)), pe, pXi, pX))
        s_, _src = TF.entry_shift(PJ[pid]['dl'], PJ[pid]['mixin'], pX)   # the #80 target (= meta pro for joint rows)
        if m: assert abs((m['pro'][0] - pe) - s_) < 0.01, (pid, m['pro'][0] - pe, s_)
        res['pro_target_place_pro_curves'].append(OV.distance(c, OV.render(c, pe + s_, pc + s_, pXi, OV.lanes_db(pv, pXi)), pe + s_, pXi, pX))
        r = R['per'][pid]; res['baseline'].append([r['ovl_band'], r['ovl_mel']])
        pairs_param.append(r['d_param']); pairs_ovl.append(r['ovl_band'] + r['ovl_mel'])
        res['pro_place_base_curves'].append(OV.distance(c, OV.render(c, qe, qc, pXi, OV.lanes_db(curves(qe, qc, pXi, c), pXi)), qe, pXi, pX))
        if m:
            T = m['T'][int(rng.integers(len(m['T'])))]; ex, cue, X = G._triple(T)
        else:
            ex, cue, X = pe + int(rng.integers(-32, 33)), pc + int(rng.integers(-32, 33)), int(rng.choice([8, 16, 32]))
        X = max(4, int(X)); res['random'].append(OV.distance(c, OV.render(c, ex, cue, X, OV.lanes_db(curves(ex, cue, X, c), X)), ex, X, pX))
        sv = proV[int(rng.integers(len(proV)))]; sv = np.where(np.isfinite(sv), sv, med)
        res['shuffled'].append(OV.distance(c, OV.render(c, qe, qc, pXi, OV.lanes_db(sv, pXi)), qe, pXi, pX))
    out = dict(n_ovl=len(ids), load_s=round(tl, 1), eval_s=round(te, 1), sim_param=R['sim_param'])
    for k, v in res.items():
        a = np.array(v, float); out[k] = dict(band=round(float(a[:, 0].mean()), 3), mel=round(float(a[:, 1].mean()), 3),
                                               band_sd=round(float(a[:, 0].std()), 3), mel_sd=round(float(a[:, 1].std()), 3))
    out['spearman_ovl_vs_param'] = round(float(spearmanr(pairs_param, pairs_ovl)[0]), 3)
    out['S_PARAM_baseline_sd'] = round(float(np.std([r['d_param'] for r in R['per'].values()])), 4)
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()

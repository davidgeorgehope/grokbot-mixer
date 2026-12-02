#!/usr/bin/env python3
"""BAND_EQ_HIGHS_OVL table (2026-12-02, issue #61): pro outgoing-highs knob level WHILE BOTH DECKS PLAY.

pack_v4's highs.out.end_db (median +5.3 dB at 12-20 bars, clipped to the +6 dB mixer boost) is the knob level over the last
third of the bars where the outgoing deck is still audible. Those bars are mostly AFTER the pro pulled its fader down, where
NNLS deck separation leaks the incoming hats into the quiet outgoing deck (pack_v5_adaptive, fitted on better-separated
curves, has median 0.0). The engine applies end_db while its own outgoing fader is still at 0 dB, so a leak became a
+6 dB hats/crack boost under the incoming kit (Mix 12 In Your Eyes -> Remedy, the listener 2026-12-02 'drums clash').

This measures the same knob (band_eq.knob_curves, the engine's own frame) only on overlap bars: at/after the pro's fader
cross, outgoing fader within 6 dB of solo, incoming audible (> -12 dB). Rows: the 553 quality-ok ADAPTIVE deck-sep curves
(protrans/results/adaptive_feat_1129, same rows as fit_v5_adaptive). The pack itself (pack_v4) is not changed.

Model choice by leave-DJ-out CV (5 folds, MAE): length kernel (bandwidth grid as fit_len) pooled vs conditioned on the
live pair class (both decks in a drop at the window middle, band_eq.pair_feats). Writes pack_v4/highs_ovl.json.
"""
import json, os, sys, numpy as np
sys.path[:0] = ['/workspace/mixes/src2', '/workspace/mixes/protrans', os.path.dirname(os.path.abspath(__file__))]
import band_eq as B
import fit_v5_adaptive as F5
from sklearn.model_selection import GroupKFold

H = os.path.dirname(os.path.abspath(__file__))
AD = '/workspace/mixes/protrans/results/adaptive_feat_1129/deck_levels/'
OUT = os.path.join(H, 'pack_v4', 'highs_ovl.json')
HGRID = (2.0, 4.0, 8.0, 16.0, float('inf'))
MIN_BARS = 2


def rows():
    out = []
    for r in F5.adaptive_corpus_rows():
        dl = json.load(open(AD + r['id'] + '.json'))['deck_levels']; k = r['k']
        s, e = k['blend_start'], k['blend_end']; fc = k['q'].get('fader_cross')
        fa, fb, K = B.knob_curves(dl, s, e)
        idx = [j for j in range(s, e) if (fc is None or j >= fc) and fa[j] > -6 and fb[j] > -12]
        if len(idx) < MIN_BARS:
            continue
        out.append(dict(id=r['id'], dj=str(r['dj']), L=float(k['blend_bars']), cls=B.pair_class(r['x']),
                        v=round(float(np.median(K['highs'][0][idx])), 3), n_bars=len(idx)))
    return out


def main():
    R = rows()
    L = np.array([r['L'] for r in R]); V = np.array([r['v'] for r in R]); C = np.array([r['cls'] for r in R])
    dj = np.array([r['dj'] for r in R])
    folds = list(GroupKFold(5).split(L, V, dj))
    err = {}
    for h in HGRID:
        for cond in (False, True):
            e = []
            for tr, te in folds:
                for j in te:
                    m = tr if not cond else tr[C[tr] == C[j]]
                    e.append(abs(B.wmedian(V[m], L[m], L[j], h) - V[j]))
            err[(h, cond)] = float(np.mean(e))
    (h, cond) = min(err, key=lambda k: err[k])
    lo, hi = np.percentile(V, [5, 95])
    grid = {c: {str(x): round(B.wmedian(V[C == c] if cond else V, L[C == c] if cond else L, x, h), 3) for x in (8, 16, 24, 32)}
            for c in sorted(set(C))}
    T = dict(version='highs_ovl_2026-12-02', source='protrans/results/adaptive_feat_1129 (553 quality-ok adaptive curves)',
             n=len(R), n_djs=int(len(set(dj))), h=None if not np.isfinite(h) else h, by_class=bool(cond), p5=float(lo), p95=float(hi),
             cv={f'h{k[0]:g}{"_class" if k[1] else ""}': round(v, 3) for k, v in err.items()}, preview=grid,
             rows=[dict(L=r['L'], cls=r['cls'], v=r['v']) for r in R])
    json.dump(T, open(OUT, 'w'), indent=1)
    print('wrote', OUT, 'n', len(R), 'h', h, 'by_class', cond, 'cv', T['cv'], 'preview', grid)


if __name__ == '__main__':
    main()

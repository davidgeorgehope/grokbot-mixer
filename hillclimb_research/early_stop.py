"""Early-stopping simulation on the recorded val curves (TRAIN-split folds only)."""
import json, glob, numpy as np
O = 'out/'; p1 = json.load(open(O + 'p1_baseline_curves.json')); G = np.array(p1['grid'])
def stop_idx(curve, patience, tol):
    """patience on val loss measured in grid points (curve lower=better): stop at first point with no new best (> tol) for `patience` points; return best index and stop index."""
    best, bi, since = curve[0], 0, 0
    for i in range(1, len(curve)):
        if curve[i] < best - tol: best, bi, since = curve[i], i, 0
        else:
            since += 1
            if since >= patience: return bi, i
    return bi, len(curve) - 1
def table(kind_filter=None):
    rows = [r for r in p1['runs'] if kind_filter is None or r['kind'] == kind_filter]
    out = {}
    for name, f in (('1-ndcg@5', lambda r: 1 - np.array(r['val_ndcg5'])), ('1-ndcg@1', lambda r: 1 - np.array(r['val_ndcg1'])), ('d_place', lambda r: np.array(r['val_dplace']))):
        for pat in (2, 3, 5):
            bis, sis, gain = [], [], []
            for r in rows:
                c = f(r); bi, si = stop_idx(c, pat, 0.0); bis.append(G[bi]); sis.append(G[si]); gain.append(c[-1] - c[bi])
            out[(name, pat)] = (np.median(bis), np.median(sis), np.mean(sis), float(np.mean(gain)))
    return out
for kf in ('mix', 'dj'):
    print('folds held out by', kf, '(n=%d)' % len([r for r in p1['runs'] if r['kind'] == kf]))
    for (n, p), v in table(kf).items(): print(f'  {n:9s} patience={p} grid-pts: median best-iter {v[0]:.0f}  median stop-iter {v[1]:.0f}  mean stop-iter {v[2]:.0f}  (loss at end - loss at best = {v[3]:+.4f})')
for r in p1['runs']:
    nd5 = 1 - np.array(r['val_ndcg5']); dp = np.array(r['val_dplace']); print(r['kind'], r['fold'], 'best-iter ndcg5', G[nd5.argmin()], 'best-iter d_place', G[dp.argmin()], 'd_place@150', round(dp[list(G).index(150)], 3), 'd_place@min', round(dp.min(), 3), 'cpu/member(500)', round(r['cpu_per_member_s']))

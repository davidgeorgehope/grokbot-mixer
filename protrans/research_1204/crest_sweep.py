"""Independent check of the residual estimate: sweep a constant shift of deck B (-45..45 ms) over the loud overlap and score
the bar-folded onset crest of the SUM (higher = tighter). usage: crest_sweep.py meta blend[,blend...]"""
import sys, os, json, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import resid_sync as R
from scipy.ndimage import gaussian_filter1d
A = R._ARGV_ABS; M = json.load(open(A[1])); res = {}
for i in [int(x) for x in A[2].split(',')]:
    t = M['trans'][i]; s0, yA, yB = R.BD.crop_decks(M, i)
    s, e = int(float(t['start_bar']) - s0), int(float(t['end_bar']) - s0); nb = int(len(yA) / R.E.BS) - 1
    bars = list(range(max(0, s), min(e, nb)))
    ea = R.env(yA.mean(1))
    sc = {}
    for sh in range(-45, 46, 3):
        y = yA + R.shift(yB, sh); en = gaussian_filter1d(R.env(y.mean(1)), 0.5 * R.FR / 1000)
        f, _ = R.fold(en, bars); sc[sh] = round(float(f.max() / (f.mean() + 1e-9)), 3)
    best = max(sc, key=sc.get); res[i] = dict(crest_at_0=sc[0], best_shift=best, best_crest=sc[best], sweep=sc)
    print(i, res[i]['crest_at_0'], best, sc[best], flush=True); R.CACHE.clear()
print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk != 'sweep'} for k, v in res.items()}))
json.dump(res, open(A[3] if len(A) > 3 else '/dev/null', 'w'), indent=1)

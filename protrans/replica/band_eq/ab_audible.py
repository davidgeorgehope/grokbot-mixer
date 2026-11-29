#!/usr/bin/env python3
"""How different are the current-EQ and learned-EQ renders of the same blend? Per band (low <150 Hz, mid 150-2k, high >2k),
per bar of the blend window: level difference in dB (same window and alignment, so the renders line up sample for sample).
'Audible bar' = |diff| >= 2 dB (a level step most listeners hear on a band in A/B). Prints every dev pair kept in both arms."""
import json, os, sys, numpy as np, subprocess
J = '/workspace/mixes/protrans/replica/joint_work'; KEEP = '/workspace/mixes/protrans/replica/band_eq/ab_src'; SR = 22050
off = {r['id']: r for r in json.load(open(f'{J}/measure_dev27_sx_b0.json'))['rows'] if 'error' not in r}
on = {r['id']: r for r in json.load(open(f'{J}/measure_dev27_sx_b1.json'))['rows'] if 'error' not in r}
def load(p):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', p, '-ac', '1', '-ar', str(SR), '-f', 'f32le', '-'], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32)
def bands(y, bar):
    n = int(bar * SR); k = len(y) // n; F = np.fft.rfftfreq(n, 1 / SR); out = []
    for i in range(k):
        X = np.abs(np.fft.rfft(y[i * n:(i + 1) * n] * np.hanning(n))) ** 2
        out.append([10 * np.log10(X[m].sum() + 1e-12) for m in (F < 150, (F >= 150) & (F < 2000), F >= 2000)])
    return np.array(out)
res = {}
for i in sorted(set(off) & set(on)):
    a, b = [os.path.join(KEEP, os.path.basename(r['ours'])) for r in (off[i], on[i])]
    if not (os.path.exists(a) and os.path.exists(b)):
        continue
    M = json.load(open(os.path.join(KEEP, os.path.basename(on[i]['meta'])))); t = M['trans'][0]; bar = M['bar_sec']; s0 = t['start_bar'] - 8   # blend_bench clips start PRE=8 bars before the blend
    A, B = bands(load(a), bar), bands(load(b), bar)
    s, e = int(t['start_bar'] - s0), int(t['end_bar'] - s0); n = min(len(A), len(B)); s, e = max(0, s), min(n, e + 4)
    D = B[s:e] - A[s:e]
    res[i] = dict(bars=e - s, **{f'{nm}_audible_bars': int((np.abs(D[:, j]) >= 2).sum()) for j, nm in enumerate(('low', 'mid', 'high'))},
                  **{f'{nm}_max_db': round(float(np.abs(D[:, j]).max()), 1) for j, nm in enumerate(('low', 'mid', 'high'))},
                  X=t['end_bar'] - t['start_bar'])
    r = res[i]; print(f"{i:34s} bars {r['bars']:2d}  audible bars low/mid/high {r['low_audible_bars']:2d}/{r['mid_audible_bars']:2d}/{r['high_audible_bars']:2d}  max dB {r['low_max_db']}/{r['mid_max_db']}/{r['high_max_db']}")
json.dump(res, open('/workspace/mixes/protrans/replica/band_eq/ab_audible.json', 'w'), indent=1)

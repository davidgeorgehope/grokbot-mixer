#!/usr/bin/env python3
"""BAND_EQ_LATE_HANDOFF calibration (2026-12-01): reuse the 11-30 never/first/already classing of 185 st-backed corpus_v2
pro blends (never_pro_1130.json, same live source_bass_entry detector) and measure where the pro's outgoing fader is gone,
as a fraction of the blend. Writes late_handoff_pro_1201.json."""
import json, os
import numpy as np
from scipy.stats import mannwhitneyu
ROOT = '/workspace/mixes'
d = json.load(open(f'{ROOT}/protrans/research_1130/never_pro_1130.json'))

def frac(rows, k, key):
    return [(r[key] - r['bs']) / r['X'] for r in rows if r['kind'] == k and r.get(key) is not None]

def stat(v, seed=0):
    v = np.array(v, float); rng = np.random.default_rng(seed)
    bs = [np.median(rng.choice(v, len(v))) for _ in range(2000)]
    return dict(n=int(len(v)), median=float(np.median(v)), p25=float(np.percentile(v, 25)), p75=float(np.percentile(v, 75)),
                ci95=[float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))])

res = {k: {key: stat(frac(d['rows'], k, key)) for key in ('f_gone', 'b_gone', 'f_cut', 'b_cut')} for k in ('never', 'first', 'already')}
res['mannwhitney_fgone_never_vs_first'] = float(mannwhitneyu(frac(d['rows'], 'never', 'f_gone'), frac(d['rows'], 'first', 'f_gone')).pvalue)
res['note'] = __doc__
json.dump(res, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'late_handoff_pro_1201.json'), 'w'), indent=1)
for k in ('never', 'first', 'already'):
    print(k, {kk: (v['n'], round(v['median'], 3), [round(x, 3) for x in v['ci95']]) for kk, v in res[k].items()})
print('MW p', res['mannwhitney_fgone_never_vs_first'])

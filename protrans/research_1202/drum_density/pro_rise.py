"""Pro highs_rise on the adaptive deck-sep curves: summed highs of both decks over overlap bars minus the outgoing's solo highs
(the pro probe's overlap rule), to compare with dd_metrics.highs_rise on our renders."""
import json, sys, numpy as np
sys.path[:0] = ['/workspace/mixes/src2', '/workspace/mixes/protrans', '/workspace/mixes/protrans/replica/band_eq']
import band_eq as BE, fit_v5_adaptive as F5
AD = '/workspace/mixes/protrans/results/adaptive_feat_1129/deck_levels/'
out = []
for r in F5.adaptive_corpus_rows():
    dl = json.load(open(AD + r['id'] + '.json'))['deck_levels']; k = r['k']; s, e = k['blend_start'], k['blend_end']; fc = k['q'].get('fader_cross')
    fa, fb, K = BE.knob_curves(dl, s, e)
    n = len(fa); ha = np.asarray(dl['highs']['a'][:n], float); hb = np.asarray(dl['highs']['b'][:n], float)
    s0 = max(2, s)
    idx = [j for j in range(s, e) if (fc is None or j >= fc) and fa[j] > -6 and fb[j] > -12]
    if len(idx) < 2: continue
    mix = 10 * np.log10(10 ** (ha / 10) + 10 ** (hb / 10))
    out.append(dict(L=float(k['blend_bars']), cls=BE.pair_class(r['x']), highs_rise=float(np.median(mix[idx] - np.median(ha[:s0])))))
json.dump(out, open('pro_rise.json', 'w'))
for lo, hi in ((12, 20), (21, 40)):
    v = [o['highs_rise'] for o in out if lo <= o['L'] <= hi]; print(lo, hi, len(v), np.percentile(v, [10, 25, 50, 75, 90]).round(2))

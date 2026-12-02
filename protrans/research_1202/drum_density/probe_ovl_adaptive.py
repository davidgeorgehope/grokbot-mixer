"""Same probe as probe_ovl.py on the 553 quality-ok ADAPTIVE deck-sep curves (issue #27 rebuild): better-separated data."""
import json, sys, numpy as np
sys.path[:0] = ['/workspace/mixes/src2', '/workspace/mixes/protrans', '/workspace/mixes/protrans/replica/band_eq']
import band_eq as BE, fit_v5_adaptive as F5
rows = F5.adaptive_corpus_rows()
AD = '/workspace/mixes/protrans/results/adaptive_feat_1129/deck_levels/'
J = BE.PARAMS.index(('highs', 'out', 'end_db'))
out = []
for r in rows:
    dl = json.load(open(AD + r['id'] + '.json'))['deck_levels']; k = r['k']
    s, e = k['blend_start'], k['blend_end']; fc = k['q'].get('fader_cross')
    fa, fb, K = BE.knob_curves(dl, s, e)
    v4 = BE.param_vec(k)[J]
    idx = [j for j in range(s, e) if (fc is None or j >= fc) and fa[j] > -6 and fb[j] > -12]
    h = float(np.median(K['highs'][0][idx])) if len(idx) >= 2 else None
    bf = int(np.sum((fa[s:e] > -6) & (fb[s:e] > -6)))
    hbf = int(np.sum(((fa + K['highs'][0])[s:e] > -6) & ((fb + K['highs'][1])[s:e] > -6)))
    # rel frame (pro_metrics.py): each band normalised to its own p90 over the clip
    ra, rb = BE._rel(dl['all']['a'])[0], BE._rel(dl['all']['b'])[0]
    rbf = int(np.sum((ra[s:e] > -6) & (rb[s:e] > -6)))
    x = r['x']; oc, ic = BE.SECN[int(x[3])], BE.SECN[int(x[19])]
    out.append(dict(id=r['id'], dj=r['dj'], L=float(k['blend_bars']), v=None if v4 != v4 else float(v4), hi_ovl=h, fader_bf=bf, highs_bf=hbf, rel_bf=rbf,
                    cls='dd' if (oc == 'drop' and ic == 'drop') else 'other'))
json.dump(out, open('probe_ovl_adaptive.json', 'w'))
def q(v): v = np.array([x for x in v if x is not None], float); return (len(v),) + tuple(np.percentile(v, [25, 50, 75, 90]).round(2)) if len(v) else None
for lo, hi in ((12, 20), (21, 28), (29, 40), (8, 64)):
    S = [o for o in out if lo <= o['L'] <= hi]
    print(lo, hi, 'end_db(v5)', q([o['v'] for o in S]), 'ovl', q([o['hi_ovl'] for o in S]))
    print('    fader_bf', q([o['fader_bf'] for o in S]), 'rel_bf', q([o['rel_bf'] for o in S]), 'highs_bf', q([o['highs_bf'] for o in S]))
    for c in ('dd', 'other'):
        T = [o for o in S if o['cls'] == c]
        print('   ', c, len(T), 'ovl', q([o['hi_ovl'] for o in T]), 'fbf', q([o['fader_bf'] for o in T]), 'relbf', q([o['rel_bf'] for o in T]))

import json, sys, numpy as np
sys.path[:0] = ['/workspace/mixes/src2', '/workspace/mixes/protrans']
import band_eq as BE
rows = BE.corpus_rows()
FE = '/workspace/mixes/protrans/corpus_v2/features/'
J = BE.PARAMS.index(('highs', 'out', 'end_db'))
out = []
for r in rows:
    f = json.load(open(FE + r['id'] + '.json')); dl = f['deck_levels']; k = r['k']
    s, e = k['blend_start'], k['blend_end']; fc = k['q'].get('fader_cross')
    fa, fb, K = BE.knob_curves(dl, s, e)
    v4 = BE.param_vec(k)[J]
    def ovl(band, side=0, thr_out=-6.0, thr_in=-12.0):
        idx = [j for j in range(s, e) if (fc is None or j >= fc) and fa[j] > thr_out and fb[j] > thr_in]
        return (float(np.median(K[band][side][idx])) if len(idx) >= 2 else None), len(idx)
    h, n = ovl('highs'); m, _ = ovl('mids')
    # fader both-full bars (deck fader within 6 dB of its solo level) and highs both-full (fader+knob)
    bf = int(np.sum((fa[s:e] > -6) & (fb[s:e] > -6)))
    hbf = int(np.sum(((fa + K['highs'][0])[s:e] > -6) & ((fb + K['highs'][1])[s:e] > -6)))
    sa = (f['track_a'].get('sections') or {}); sb = (f['track_b'].get('sections') or {})
    X = float(k['blend_bars']); x = r['x']
    # class from the live pair features: section of each deck at the window middle (index 3 of each deck's 5 section codes)
    oc, ic = BE.SECN[int(x[1 + 2])], BE.SECN[int(x[1 + 16 + 2])]
    out.append(dict(id=r['id'], dj=r['dj'], L=X, v4=None if v4 != v4 else float(v4), hi_ovl=h, mid_ovl=m, n_ovl=n, fader_bf=bf, highs_bf=hbf,
                    cls='dd' if (oc == 'drop' and ic == 'drop') else 'other', oc=oc, ic=ic))
json.dump(out, open('probe_ovl.json', 'w'))
def q(v): v = np.array([x for x in v if x is not None], float); return (len(v),) + tuple(np.percentile(v, [25, 50, 75, 90]).round(2)) if len(v) else None
for lo, hi in ((8, 11), (12, 20), (21, 28), (29, 40), (8, 64)):
    S = [o for o in out if lo <= o['L'] <= hi]
    print(lo, hi, 'v4', q([o['v4'] for o in S]), 'ovl', q([o['hi_ovl'] for o in S]), 'mid_ovl', q([o['mid_ovl'] for o in S]))
    print('    fader_bf', q([o['fader_bf'] for o in S]), 'highs_bf', q([o['highs_bf'] for o in S]))
    for c in ('dd', 'other'):
        T = [o for o in S if o['cls'] == c]
        print('   ', c, len(T), 'ovl', q([o['hi_ovl'] for o in T]), 'fbf', q([o['fader_bf'] for o in T]), 'hbf', q([o['highs_bf'] for o in T]))

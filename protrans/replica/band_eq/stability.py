#!/usr/bin/env python3
"""v3 handoff stability: same pro blend measured from the 24 s-pre clip (stored) and the 60 s-pre clip (wide_window.json).
Positions compared in bars relative to the listed mix-in, and the swap relative to the pro's own fader cross."""
import json, sys, numpy as np
sys.path.insert(0, '/workspace/mixes/src2'); import band_eq as B
W = json.load(open('/workspace/mixes/protrans/replica/band_eq/wide_window.json')); W = W['rows'] if isinstance(W, dict) else W
F = '/workspace/mixes/protrans/corpus_v2/features'; NARROW_PRE = float(sys.argv[1]) if len(sys.argv) > 1 else 24.0
rows = []
for r in W:
    dn = json.load(open(f'{F}/{r["id"]}.json'))['deck_levels']; dw = r['dl_wide']
    hn, hw = B.handoffs(dn), B.handoffs(dw)
    def rel(h, d, pre, key):
        return None if h[key] is None else round(h[key] - pre / d['bar_sec'], 1)
    o = dict(id=r['id'], group='zero' if r['narrow_swap'] == 0 else 'control')
    for key in ('fader_cross', 'bass_swap', 'mids_swap', 'highs_swap'):
        o[key] = (rel(hn, dn, NARROW_PRE, key), rel(hw, dw, r['pre_s'], key))
    for h, d, pre, tag in ((hn, dn, NARROW_PRE, 'n'), (hw, dw, r['pre_s'], 'w')):
        o['swap_vs_fader_' + tag] = None if h['bass_swap'] is None or h['fader_cross'] is None else h['bass_swap'] - h['fader_cross']
    rows.append(o)
summ = {}
for key in ('fader_cross', 'bass_swap', 'mids_swap', 'highs_swap'):
    both = [abs(o[key][0] - o[key][1]) for o in rows if None not in o[key]]
    cens = sum((o[key][0] is None) != (o[key][1] is None) for o in rows)
    summ[key] = dict(both_measured=len(both), within_2_bars=sum(x <= 2 for x in both), median_abs_diff=float(np.median(both)) if both else None,
                     max_abs_diff=max(both) if both else None, censored_in_one_only=cens, censored_in_both=sum(o[key] == (None, None) for o in rows))
for o in rows:
    print(o['group'][:4], o['id'][:34].ljust(34), ' '.join(f"{k[:5]}={o[k]}" for k in ('fader_cross', 'bass_swap', 'mids_swap', 'highs_swap')), 'swap-fader', o['swap_vs_fader_n'], o['swap_vs_fader_w'])
print(json.dumps(summ, indent=1))
json.dump(dict(rows=rows, summary=summ), open('/workspace/mixes/protrans/replica/band_eq/stability_v3.json', 'w'), indent=1)

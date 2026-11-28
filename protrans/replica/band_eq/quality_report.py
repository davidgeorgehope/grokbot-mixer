#!/usr/bin/env python3
"""v3 filter: survival on the kept corpus (by DJ and by style), and 24 s vs 60 s stability on the 19-pair sample under it."""
import json, os, sys, collections, numpy as np
sys.path.insert(0, '/workspace/mixes/src2'); sys.path.insert(0, '/workspace/mixes/protrans')
import band_eq as B, pro_exclusions as E
R = '/workspace/mixes/protrans'; ex = E.excluded_ids(force=True)
rows = []
for line in open(f'{R}/corpus_v2/accepted.jsonl'):
    rec = json.loads(line)
    if not B.keep_id(rec, ex):
        continue
    fp = rec['feature_path']; feat = json.load(open(fp if os.path.isabs(fp) else f'{R}/corpus_v2/{fp}'))
    dl = feat.get('deck_levels')
    if not dl:
        continue
    k = B.measure_knobs(dl)
    if k is None or k['truncated']:
        continue
    q = B.quality(dl)
    rows.append(dict(id=rec['id'], dj=rec.get('dj'), ok=q['ok'], observed=q['observed'], reasons=q['reasons'],
                     bass_swap=q['bass_swap'], fader_cross=q['fader_cross'], old_swap_frac=k.get('bass_swap_frac'),
                     style=(feat.get('pro_decision') or {}).get('style'), overlap=feat.get('overlap_bars')))
N = len(rows); S = [r for r in rows if r['ok']]
print('kept-corpus rows', N, 'observed', sum(r['observed'] for r in rows), 'pass filter', len(S))
rc = collections.Counter(x for r in rows for x in r['reasons']); print('reasons', rc.most_common())
dj = collections.Counter(r['dj'] for r in rows); djs = collections.Counter(r['dj'] for r in S)
tab = sorted(((d, dj[d], djs.get(d, 0), djs.get(d, 0) / dj[d]) for d in dj), key=lambda t: -t[1])
for t in tab:
    print(f'  {str(t[0])[:22]:22s} {t[1]:4d} -> {t[2]:4d} ({t[3]:.0%})  share {t[1]/N:.1%} -> {t[2]/max(1,len(S)):.1%}')
# style proxies (no style label in the corpus): old swap-frac group and overlap length
z = lambda rs: np.mean([r['old_swap_frac'] == 0 for r in rs if r['old_swap_frac'] is not None])
ov = lambda rs: np.median([r['overlap'] for r in rs if r['overlap'] is not None])
print(f'old zero-swap share {z(rows):.1%} -> {z(S):.1%}; overlap bars median {ov(rows):.1f} -> {ov(S):.1f}')
# stability under the filter
W = json.load(open(f'{R}/replica/band_eq/wide_window.json')); W = W['rows'] if isinstance(W, dict) else W
st = []
for r in W:
    dn = json.load(open(f'{R}/corpus_v2/features/{r["id"]}.json'))['deck_levels']; dw = r['dl_wide']
    qn, qw = B.quality(dn), B.quality(dw)
    o = dict(id=r['id'], group='zero' if r['narrow_swap'] == 0 else 'control', ok_n=qn['ok'], ok_w=qw['ok'], why_n=qn['reasons'], why_w=qw['reasons'])
    for key in ('fader_cross', 'bass_swap', 'mids_swap'):
        a = None if qn[key] is None else qn[key] - 24.0 / dn['bar_sec']; b = None if qw[key] is None else qw[key] - r['pre_s'] / dw['bar_sec']
        o[key] = (a, b)
    st.append(o)
both = [o for o in st if o['ok_n'] and o['ok_w']]
summ = dict(n=len(st), pass_24s=sum(o['ok_n'] for o in st), pass_60s=sum(o['ok_w'] for o in st), pass_both=len(both))
for key in ('fader_cross', 'bass_swap', 'mids_swap'):
    d = [abs(o[key][0] - o[key][1]) for o in both if None not in o[key]]
    summ[key] = dict(measured=len(d), within_2=sum(x <= 2 for x in d), frac=round(sum(x <= 2 for x in d) / max(1, len(both)), 3), max=round(max(d), 1) if d else None)
# the risky direction: passes on the 24 s clip (what we train on) but disagrees with the 60 s clip
summ['pass24_disagree60_bass'] = [o['id'] for o in st if o['ok_n'] and (None in o['bass_swap'] or abs(o['bass_swap'][0] - o['bass_swap'][1]) > 2)]
for o in st:
    print(o['group'][:4], o['id'][:32].ljust(32), 'ok', o['ok_n'], o['ok_w'], {k: tuple(None if v is None else round(v, 1) for v in o[k]) for k in ('fader_cross', 'bass_swap', 'mids_swap')}, o['why_n'][:2], o['why_w'][:2])
print(json.dumps(summ, indent=1))
json.dump(dict(survival=dict(n=N, observed=sum(r['observed'] for r in rows), passed=len(S), reasons=rc, by_dj=tab), stability=summ, rows=st, corpus=rows),
          open(f'{R}/replica/band_eq/quality_v3.json', 'w'), indent=1, default=str)

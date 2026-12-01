#!/usr/bin/env python3
"""BAND_EQ_NEVER_RIDE calibration (2026-11-30): on st-backed corpus_v2 pro blends (band_eq_pro.json rows, MC/quarantine
already excluded there), class each blend by the live incoming-bass detector (band_eq.source_bass_entry on the incoming
source lows over the pro's blend window, mapped through the corpus locate_b anchor), then measure where the pro's outgoing
bass leaves relative to the outgoing fader. Writes never_pro_1130.json. Alignment is +-~1 bar (locate anchor at 174 BPM);
the shift test re-runs the classing at +-2 bars."""
import json, os, sys
import numpy as np
ROOT = '/workspace/mixes'
sys.path.insert(0, f'{ROOT}/src2')
import band_eq as B

def rows(shift=0.0):
    d = json.load(open(f'{ROOT}/protrans/replica/band_eq/band_eq_pro.json'))
    out = []
    for r in (x for x in d['rows'] if x.get('ok')):
        f = f'{ROOT}/protrans/corpus_v2/features/{r["id"]}.json'
        if not os.path.exists(f):
            continue
        ft = json.load(open(f)); yb = ft['track_b']['yt']; lb = (ft.get('cue') or {}).get('locate_b') or {}
        p = next((f'{s}/{yb}.json' for s in (f'{ROOT}/src2/st', f'{ROOT}/src2_pin_n1121/st') if os.path.exists(f'{s}/{yb}.json')), None)
        if not p or not lb.get('track_t') or lb.get('mix_t') is None:
            continue
        st = json.load(open(p)); lo = st['bar'].get('low')
        if lo is None:
            continue
        downs = np.array(st['downs']); b0 = float(np.interp(lb['track_t'] * st['orig_bpm'] / 174.0, downs, np.arange(len(downs))))
        off = b0 - lb['mix_t'] * 174 / 240.0 + shift
        try:
            bar, kind = B.source_bass_entry(lo, r['blend_start'] + off, r['blend_end'] + off)
        except B.BandEqError:
            continue
        out.append(dict(id=r['id'], dj=r.get('dj'), kind=kind, X=r['blend_bars'], f_gone=r['fader']['out_gone_bar'], b_gone=r['bass']['out_gone_bar'],
                        f_cut=r['fader']['out_cut_bar'], b_cut=r['bass']['out_cut_bar'], bs=r['blend_start']))
    return out

def stat(v, seed=0):
    v = np.array([x for x in v if x is not None], float)
    if not len(v):
        return None
    rng = np.random.default_rng(seed); bs = [np.median(rng.choice(v, len(v))) for _ in range(2000)]
    return dict(n=int(len(v)), median=float(np.median(v)), p25=float(np.percentile(v, 25)), p75=float(np.percentile(v, 75)),
                ci95=[float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))])

def summary(rs):
    res = {}
    for k in ('already', 'first', 'never'):
        g = [o for o in rs if o['kind'] == k]
        res[k] = dict(n=len(g),
                      bass_gone_minus_fader_gone=stat([o['b_gone'] - o['f_gone'] for o in g if o['b_gone'] is not None and o['f_gone'] is not None]),
                      bass_gone_frac=stat([(o['b_gone'] - o['bs']) / o['X'] for o in g if o['b_gone'] is not None]))
    return res

if __name__ == '__main__':
    rs = rows()
    res = dict(note=__doc__, n=len(rs), summary=summary(rs),
               shift_test={str(s): summary(rows(s)) for s in (-2.0, 2.0)}, rows=rs)
    json.dump(res, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'never_pro_1130.json'), 'w'), indent=1)
    for k, v in res['summary'].items():
        print(k, v['n'], v['bass_gone_minus_fader_gone'], v['bass_gone_frac'])
    for s, sm in res['shift_test'].items():
        print('shift', s, {k: (v['n'], (v['bass_gone_minus_fader_gone'] or {}).get('median')) for k, v in sm.items()})

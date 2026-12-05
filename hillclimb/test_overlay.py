"""Overlay-term validation as tests (run before every RELOCK; a check that fails the PRO means a grader bug).
Live checks recompute the cheap variants from the locked features; candidate-dependent numbers come from
data/overlay/VALIDATION.json written by validate_overlay.py for the frozen baseline at relock time."""
import json, os, sys
import numpy as np
HC = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HC)
import overlay as OV
DATA = os.path.join(HC, 'data', 'overlay')
_C = {}


def cache():
    if not _C:
        sp = json.load(open(os.path.join(HC, 'split.json')))['assign']
        _C['c'] = {k: v for k, v in OV.load(DATA).items() if sp[k.rsplit('__', 1)[0]] == 'heldout'}
        b = json.load(open(os.path.join(HC, 'data/band_rows.json')))
        sp2 = sp; rows = b['rows']
        V = np.array([[np.nan if v is None else v for v in r['v']] for r in rows], float)
        tr = np.array([sp2[r['mix']] == 'train' for r in rows]); _C['med'] = np.nanmedian(V[tr], 0)
        _C['V'] = {r['id']: V[i] for i, r in enumerate(rows)}; _C['L'] = {r['id']: r['blend_bars'] for r in rows}
        _C['meta'] = {m['id']: m for m in json.load(open(os.path.join(HC, 'data/joint/meta.json')))}
    return _C


def variants():
    C = cache(); rng = np.random.default_rng(20261205); ids = sorted(C['c']); out = {k: [] for k in ('actual', 'pro', 'shuffled', 'random')}
    pv_all = [C['V'][i] for i in ids if i in C['V']]
    for pid in ids:
        c = C['c'][pid]; m = C['meta'].get(pid)
        pX = (m['pro'][2] if m and m['pro'][2] else C['L'].get(pid)) or 16; X = max(4, int(round(pX)))
        pe, pc = c['ob'], c['ib']; sh = ((c['xc'] if c['xc'] is not None else c['je']) - X / 2) - c['je']
        pv = np.where(np.isfinite(C['V'][pid]), C['V'][pid], C['med']) if pid in C['V'] else C['med']
        d = lambda ex, cue, XX, g: sum(OV.distance(c, OV.render(c, ex, cue, XX, g), ex, XX, pX))
        out['actual'].append(d(pe, pc, X, 'actual'))
        out['pro'].append(d(pe + sh, pc + sh, X, OV.lanes_db(pv, X)))
        sv = pv_all[int(rng.integers(len(pv_all)))]; sv = np.where(np.isfinite(sv), sv, C['med'])
        out['shuffled'].append(d(pe + sh, pc + sh, X, OV.lanes_db(sv, X)))
        rx = int(rng.choice([8, 16, 32])); re_, rc = pe + int(rng.integers(-48, 49)), pc + int(rng.integers(-48, 49))
        out['random'].append(d(re_, rc, rx, OV.lanes_db(C['med'], rx)))
    return {k: float(np.mean(v)) for k, v in out.items()}, len(ids)


def test_coverage():
    assert len(cache()['c']) >= 200   # >= 200 of 261 held-out pairs carry overlay audio


def test_pro_own_render_is_near_floor():
    v, _ = variants()
    assert v['actual'] < 6.0, v                     # pro's measured deck levels on the real sources ~ the pro's mix
    assert v['actual'] < min(v['pro'], v['shuffled'], v['random']), v


def test_pro_params_beat_shuffled_and_random():
    v, _ = variants()
    assert v['pro'] < v['shuffled'] < v['random'], v
    assert v['random'] - v['pro'] > 4.0, v          # random placement is CLEARLY worse (band+mel dB)


def test_baseline_between_pro_and_random_and_correlation():
    j = json.load(open(os.path.join(DATA, 'VALIDATION.json')))
    s = lambda k: j[k]['band'] + j[k]['mel']
    assert s('pro_actual') < s('pro_param') < s('baseline') < s('random'), j
    assert 0.1 < j['spearman_ovl_vs_param'] < 0.9, j  # related to the param term, not a copy of it


def test_constants_frozen():
    import grader
    assert grader.S_PARAM and grader.S_BAND and grader.S_MEL
    j = json.load(open(os.path.join(DATA, 'VALIDATION.json')))
    assert abs(grader.S_PARAM - j['S_PARAM_baseline_sd']) < 1e-3
    assert abs(grader.S_BAND - j['baseline']['band_sd']) < 1e-3 and abs(grader.S_MEL - j['baseline']['mel_sd']) < 1e-3

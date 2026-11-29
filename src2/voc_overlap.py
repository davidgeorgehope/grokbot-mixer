"""VOC_LEARNED=1 (2026-11-29, off by default; rollback VOCPEN_LEARNED_OFF=1).

Replace the hand-coded vocal-overlap weight (plan_search VOCPEN / mix_simple VPEN, and
the SOFT=0 zero-bar search ban) with a price at the pro rate, conditioned on how the
two vocals sit together — not a flat per-bar penalty.

Pro table: protrans/replica/vocoverlap/voc_overlap_pro.json
(analyze_pro.py on 49 admitted pro blends with Demucs blend-crop stems; 1 MC-dip
excluded). Feature priced: both_lead_bars = bars where both decks have a lead vocal
(stem within 6 dB of that track's p95) and both mid/high fader gains > 0.3, under
the planned equal-power crossfader. Bins [0], [1-2], [3-7], [8+]; cost =
UNIT * -ln(p(bin)/max p). Call-and-response (pros take turns; xor_frac p50 = 0.80
when they overlap at all) almost always lands in 0 or 1-2. Long simultaneous leads
land in 8+.

The hard V1 check stays a veto at the pro p95 (checks.V1_MAX_BARS, currently 13.75).
When this flag is on, search uses that same veto instead of banning any both-singing
bar. No silent fallback to VOCPEN/VPEN: missing vocal data turns this term off
(same as mix_simple's VOCOFF), it does not restore the old hand weight.

Joint (ML) picker: prior_nats adds the same nats (no free weight). joint_parity.json
voc_learned = read.
"""
from __future__ import annotations
import os, json, math, numpy as np

UNIT = float(os.environ.get('VOC_LEARNED_UNIT', 8))  # same unit as data_limits / section_exit
V1_MAX_DEFAULT = 13.75  # checks.V1_MAX_BARS; also readable from env
_P = None
_BIN_NATS = None


def _on(v):
    return str(v or '').strip().lower() not in ('', '0', 'false', 'none', 'no', 'off')


def flag_on(env=None):
    e = env or os.environ
    return _on(e.get('VOC_LEARNED')) and not _on(e.get('VOCPEN_LEARNED_OFF'))


def v1_max(env=None):
    e = env or os.environ
    return float(e.get('V1_MAX_BARS', V1_MAX_DEFAULT))


def pro():
    global _P
    if _P is None:
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..',
                         'protrans', 'replica', 'vocoverlap', 'voc_overlap_pro.json')
        _P = json.load(open(p))
    return _P


def _bin_nats():
    global _BIN_NATS
    if _BIN_NATS is None:
        bins = pro()['bins_both_lead']
        n = float(pro()['n'])
        counts = [max(b['n'], 0) for b in bins]
        pmax = max(counts) / n
        out = []
        for b in bins:
            p = max(b['n'] / n, 1e-3)
            out.append(dict(lo=int(b['lo']), hi=(None if b['hi'] is None else int(b['hi'])),
                            n=int(b['n']), p=b['n'] / n, nats=-math.log(p / pmax)))
        _BIN_NATS = out
    return _BIN_NATS


def bin_of(n_both_lead):
    n = int(max(0, n_both_lead))
    for b in _bin_nats():
        if b['hi'] is None:
            if n >= b['lo']:
                return b
        elif b['lo'] <= n <= b['hi']:
            return b
    return _bin_nats()[-1]


def nats_both_lead(n_both_lead):
    """>= 0 nats; 0 for the modal bin (no simultaneous leads)."""
    n = float(bin_of(n_both_lead)['nats'])
    return 0.0 if n <= 1e-12 else n


def cost_both_lead(n_both_lead):
    """Engine-path search cost (UNIT * nats)."""
    return UNIT * nats_both_lead(n_both_lead)


def features(vA, rvA, wa, vB, rvB, wb, gains=None, rel=None, gain_min=None, lead_db=None):
    """Per-window vocal-overlap features under an equal-power (or supplied) crossfader.

    Same audible-vocal rule as plan_search.vocal_xfade_count / mix_simple V
    (within rel dB of the track p95, gain > gain_min). both_lead additionally
    requires each stem to be within lead_db of its own p95. Missing / constant
    voc data (rv not finite, the VOCOFF case) returns no_data=True and zeros.
    """
    P = pro()
    rel = P['rel_db'] if rel is None else rel
    gain_min = P['gain_min'] if gain_min is None else gain_min
    lead_db = P['lead_db'] if lead_db is None else lead_db
    floor = P['floor_db']
    X = len(wa)
    empty = dict(no_data=True, v1=0, both_lead=0, xor=0, max_run=0, xor_frac=None, bclass='no_data')
    if X == 0 or not (np.isfinite(rvA) and np.isfinite(rvB)):
        return empty
    vA = np.asarray(vA, float); vB = np.asarray(vB, float)
    tha, thb = max(rvA - rel, floor), max(rvB - rel, floor)
    v1 = both_lead = xor = run = mx = 0
    for k, (xa, xb) in enumerate(zip(wa, wb)):
        if gains is None:
            x = (k + 0.5) / X
            ga, gb = float(np.cos(x * np.pi / 2)), float(np.sin(x * np.pi / 2))
        else:
            ga, gb = float(gains[0][k]), float(gains[1][k])
        a_ok = 0 <= xa < len(vA); b_ok = 0 <= xb < len(vB)
        a_src = a_ok and vA[xa] > tha
        b_src = b_ok and vB[xb] > thb
        a_v = a_src and ga > gain_min
        b_v = b_src and gb > gain_min
        a_lead = a_v and vA[xa] > rvA - lead_db
        b_lead = b_v and vB[xb] > rvB - lead_db
        if a_v and b_v:
            v1 += 1
            run += 1
            mx = max(mx, run)
            if a_lead and b_lead:
                both_lead += 1
        else:
            run = 0
            if a_v or b_v:
                xor += 1
    anyv = v1 + xor
    xor_frac = (xor / anyv) if anyv else None
    # blend-level class (for logs / tests; the price uses both_lead bins)
    if v1 == 0:
        bclass = 'no_overlap'
    elif xor_frac is not None and xor_frac >= 0.6 and both_lead <= 2:
        bclass = 'call_response'
    elif both_lead >= 4 and both_lead >= 0.5 * max(v1, 1):
        bclass = 'both_lead'
    else:
        bclass = 'mixed_overlap'
    return dict(no_data=False, v1=int(v1), both_lead=int(both_lead), xor=int(xor),
                max_run=int(mx), xor_frac=xor_frac, bclass=bclass)


def cost_from_feat(feat):
    if not feat or feat.get('no_data'):
        return 0.0
    return cost_both_lead(feat['both_lead'])


def nats_from_feat(feat):
    if not feat or feat.get('no_data'):
        return 0.0
    return nats_both_lead(feat['both_lead'])


def cost_from_window(w):
    """plan_search table window: uses voc_lead stored at table build. 0 if missing/no_data (no VOCPEN fallback)."""
    if w.get('voc_nodata'):
        return 0.0
    if 'voc_lead' not in w:
        return 0.0
    return cost_both_lead(w['voc_lead'])


def nats_from_window(w):
    if w.get('voc_nodata') or 'voc_lead' not in w:
        return 0.0
    return nats_both_lead(w['voc_lead'])


def search_veto(w, env=None):
    """Hard search reject for vocal overlap. Flag off: any both-singing bar (legacy).
    Flag on: only above the pro-p95 V1 veto. Missing voc data never vetoes."""
    if isinstance(w, dict):
        if w.get('voc_nodata'):
            return False
        v = w.get('voc', 0)
    else:
        v = w
    if flag_on(env):
        return v > v1_max(env)
    return v > 0


_ST, _YTS = {}, {}


def _st(yt):
    if yt in _ST:
        return _ST[yt]
    roots = []
    if os.environ.get('PROTRANS_SRC2'):
        roots.append(os.path.join(os.environ['PROTRANS_SRC2'], 'st'))
    roots += [os.path.join(os.path.dirname(os.path.abspath(__file__)), 'st'),
              '/workspace/mixes/src2/st']
    g = None
    for root in roots:
        fp = os.path.join(root, f'{yt}.json')
        if os.path.exists(fp):
            g = json.load(open(fp)); break
    _ST[yt] = g
    return g


def _yts(r):
    i = r.get('id')
    if i in _YTS:
        return _YTS[i]
    yts = None
    for k in ('yt_a', 'a_yt'):
        if r.get(k) and r.get({'yt_a':'yt_b','a_yt':'b_yt'}[k]):
            yts = (r[k], r[{'yt_a':'yt_b','a_yt':'b_yt'}[k]]); break
    if yts is None and isinstance(r.get('a'), dict) and r['a'].get('yt') and isinstance(r.get('b'), dict):
        yts = (r['a']['yt'], r['b']['yt'])
    if yts is None and i:
        fp = f'/workspace/mixes/protrans/corpus_v2/features/{i}.json'
        if os.path.exists(fp):
            f = json.load(open(fp)); yts = (f['track_a']['yt'], f['track_b']['yt'])
    _YTS[i] = yts
    return yts


def _voc_lane(g):
    if not g:
        return None, None
    v = (g.get('bar') or {}).get('voc')
    if not v:
        return None, None
    v = np.asarray(v, float)
    if len(v) == 0 or not np.isfinite(v).any() or float(np.ptp(v)) == 0:
        return None, None
    return v, float(np.percentile(v, 95))


def nats_for_triple(r, t, env=None):
    """Joint-picker prior: nats of this (exit, cue, length) window. 0 if flag off or no voc data."""
    if not flag_on(env):
        return 0.0
    yts = _yts(r)
    if not yts:
        return 0.0
    vA, rvA = _voc_lane(_st(yts[0])); vB, rvB = _voc_lane(_st(yts[1]))
    if vA is None or vB is None:
        return 0.0
    X = int(t['X']); a0 = int(t['ex']) - 1; b0 = int(t['cue']) - 1
    wa, wb = list(range(a0, a0 + X)), list(range(b0, b0 + X))
    return nats_from_feat(features(vA, rvA, wa, vB, rvB, wb))

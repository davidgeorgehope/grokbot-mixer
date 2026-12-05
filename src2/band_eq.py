"""BAND_EQ (2026-11-29, on by default with pack_v4 + incoming-bass-timed cut; rollback BAND_EQ_OFF=1 or BAND_EQ=0).

A DJ mixer has four independent automations per deck: the channel fader plus
three EQ knobs (low <150 Hz, mid 150-2000 Hz, high >2000 Hz — the same split
as engine.py). This module measures those curves on pro transitions and, when
the flag is on, both the default engine and the joint picker choose per-blend
EQ curves learned from that distribution. Hard checks still only veto.

Promoted 2026-11-29 after dev27 + fresh18 (default + joint, 16- and 32-bar) on real audible faults
(hard fails, lows-hole, pump, bass handoff). Rollback: BAND_EQ_OFF=1 or BAND_EQ=0. The v3 8-template
pack stays at pack/ (BAND_EQ_PACK) because 16-bar v3 still beats v4+in-bass on hard fails and v2.
Pro tables: protrans/replica/band_eq/band_eq_pro.json (written by measure_corpus).

A candidate length-aware pack fitted on the 553 quality-ok adaptive deck-sep
curves (issue #27) lives at pack_v5_adaptive/. It is off by default. Opt in with
BAND_EQ_ADAPTIVE=1 or BAND_EQ_PACK=.../pack_v5_adaptive. The live pack stays
pack_v4; BAND_EQ_PACK always wins when set.

2026-11-29: when the incoming track's own low band enters mid-blend (first bars
that sit at the track's loud lows — 80th percentile, same body idea as sections.py),
the outgoing bass cut is anchored on that entry, then delayed by the already-learned
both_full_bars overlap. The extra delay after entry is 0 (pro median of
max(0, bass_swap - entry) on mid-window st-backed pro blends). If the incoming
bass is already present at the window start, or never reaches body in/just after
the window, the cut stays on the fader-cross + swap_vs_fader anchor (logged).
"""
from __future__ import annotations
import json, os, math, sys
import numpy as np

BANDS = ('bass', 'mids', 'highs')
FADER = 'all'
REL_ON, REL_FULL, REL_OFF = -12.0, -6.0, -18.0
REL_WIN = -30.0          # blend-window edge: quieter than 'audible', so a long fader rise is not clipped
BOTH_LOWS, BOTH_FULL = -18.0, -6.0
SUST = 2


def _on(v):
    return str(v or '').strip().lower() not in ('', '0', 'false', 'none', 'no', 'off')


def flag_on(env=None):
    """On by default. Rollback: BAND_EQ_OFF=1, or an explicit BAND_EQ=0."""
    e = env or os.environ
    if _on(e.get('BAND_EQ_OFF')):
        return False
    if 'BAND_EQ' in e and not _on(e.get('BAND_EQ')):
        return False
    return True


def _rel(x, floor=-80.0):
    x = np.asarray(x, float)
    loud = x[np.isfinite(x) & (x > floor)]
    if loud.size < 4:
        return x, None
    ref = float(np.percentile(loud, 90))
    return x - ref, ref


def _first(mask, k=SUST, start=0):
    m = np.asarray(mask, bool)
    for i in range(max(0, int(start)), len(m) - k + 1):
        if m[i:i + k].all():
            return int(i)
    return None


def _last_on(mask, k=SUST):
    m = np.asarray(mask, bool)
    idx = None
    for i in range(0, len(m) - k + 1):
        if m[i:i + k].all():
            idx = int(i + k)  # first bar after the last sustained-on run
    return idx


def _frac(bar, start, end):
    span = max(1e-6, float(end) - float(start))
    if bar is None:
        return None
    return round(float(np.clip((bar - start) / span, 0.0, 1.0)), 3)


def _drop_span(x, start, end):
    """Bars from first < -3 dB to first < -20 dB inside the window; None if no fade."""
    sl = x[start:end]
    if sl.size < 2:
        return None
    a3 = _first(sl < -3.0, 1)
    a20 = _first(sl < -20.0, 1)
    if a3 is None or a20 is None or a20 < a3:
        return None
    return int(a20 - a3)


def _shape(x, start, end):
    """late (>0.55) / early (<0.45) / linear, from where the halfway drop sits."""
    sl = np.asarray(x[start:end], float)
    if sl.size < 4:
        return None
    i0 = _first(sl < -3.0, 1)
    i1 = _first(sl < -20.0, 1)
    if i0 is None or i1 is None or i1 <= i0:
        return None
    mid = sl[i0] + 0.5 * (sl[i1] - sl[i0])
    hit = _first(sl[i0:i1 + 1] <= mid, 1)
    if hit is None:
        return None
    u = hit / max(1, i1 - i0)
    return 'late' if u > 0.55 else 'early' if u < 0.45 else 'linear'


def measure_levels(dl):
    """Compact EQ / fader events from a corpus_v2 deck_levels block.

    deck_levels holds per-bar NNLS deck gains in dB (fader x EQ already
    multiplied). Fader proxy is the 'all' band; EQ residual is band minus all.
    Returns None when the clip is too short or neither deck is established.
    """
    if not dl or not all(b in dl for b in (FADER,) + BANDS):
        return None
    n = int(dl.get('n_bars') or len(dl[FADER]['a']))
    if n < 8:
        return None
    rel, ref = {}, {}
    for name in (FADER,) + BANDS:
        ra, re_a = _rel(dl[name]['a'][:n])
        rb, re_b = _rel(dl[name]['b'][:n])
        if re_a is None and re_b is None:
            return None
        rel[name] = (ra, rb)
        ref[name] = (re_a, re_b)

    a_all, b_all = rel[FADER]
    # Incoming start: first time any incoming band lifts 6 dB off its opening floor (or crosses REL_WIN).
    # Outgoing end: last bar any outgoing band is still above REL_WIN. This is the full mixer move,
    # not just the region where both faders are already loud (that clipped bass swaps that lead the fader).
    def first_lift(x):
        base = float(np.median(x[:min(3, len(x))]))
        thr = max(base + 6.0, REL_WIN)
        return _first(x > thr, k=1)
    in_hits = [first_lift(rel[b][1]) for b in (FADER,) + BANDS]
    in_hits = [h for h in in_hits if h is not None]
    out_ends = [_last_on(rel[b][0] > REL_WIN, k=1) for b in (FADER,) + BANDS]
    out_ends = [h for h in out_ends if h is not None]
    if not in_hits and not out_ends:
        return None
    start = 0 if not in_hits else int(min(in_hits))
    end = n if not out_ends else int(max(out_ends))
    end = min(n, max(end, start + 4))
    length = end - start
    if length < 4:
        return None
    truncated = bool(start == 0 and b_all[0] > REL_FULL)

    def band_events(name):
        a, b = rel[name]
        est = _first(a > REL_ON)
        # Overtake: incoming bass catches outgoing, and at least one low end is
        # still in the mix. Do not require incoming already at -18 dB — mid-handoff
        # both can sit around -20 dB for a few bars.
        live = (a > REL_WIN) | (b > REL_WIN)
        swap = None
        if est is not None:
            swap = _first((b >= a - 1.0) & live, start=est + 1)
        elif _first(b > REL_ON) is not None:
            swap = _first((b >= a - 1.0) & live)
        in_arr = _first(b > REL_FULL)
        out_cut = _first(a < REL_FULL, start=(est or 0) + 1)
        out_gone = _first(a < REL_OFF, start=(est or 0) + 1)
        # both_bars: both lows are present (above the window floor). both_full_bars: both
        # sit near full level (the mud case). A 'cut' is a gap: outgoing already below the
        # floor before incoming has left it.
        both = int(np.sum((a[start:end] > REL_WIN) & (b[start:end] > REL_WIN)))
        full = int(np.sum((a[start:end] > BOTH_FULL) & (b[start:end] > BOTH_FULL)))
        both_aud = int(np.sum((a[start:end] > BOTH_LOWS) & (b[start:end] > BOTH_LOWS)))
        # EQ residual vs the broadband fader, early (first third) and late (last third)
        eq_a = a - a_all
        eq_b = b - b_all
        t1, t2 = start + max(1, length // 3), end - max(1, length // 3)

        def med(x, lo, hi):
            sl = x[lo:hi]
            sl = sl[np.isfinite(sl)]
            return None if sl.size == 0 else round(float(np.median(sl)), 2)

        ride_out = med(eq_a, start, t1)
        # a ride-up: outgoing band stays hotter than the fader by >= 6 dB in the first half
        # while the fader is already falling
        return dict(
            swap_bar=swap, swap_frac=_frac(swap, start, end),
            in_arrive_bar=in_arr, in_arrive_frac=_frac(in_arr, start, end),
            out_cut_bar=out_cut, out_cut_frac=_frac(out_cut, start, end),
            out_gone_bar=out_gone, out_gone_frac=_frac(out_gone, start, end),
            out_fade_3to20=_drop_span(a, start, end),
            out_shape=_shape(a, start, end),
            both_bars=both, both_full_bars=full, both_aud_bars=both_aud,
            in_hold_db=med(b, start, swap if swap is not None else t1),
            out_eq_early_db=med(eq_a, start, t1), out_eq_late_db=med(eq_a, t2, end),
            in_eq_early_db=med(eq_b, start, t1), in_eq_late_db=med(eq_b, t2, end),
        )

    ev = {name: band_events(name) for name in (FADER,) + BANDS}
    bass = ev['bass']
    ba, bb = rel['bass']
    out_dead = _first(ba < REL_WIN, start=start)
    in_live = _first(bb > REL_WIN, start=start)
    gap = out_dead is not None and in_live is not None and out_dead < in_live
    mode = 'cut' if (gap or bass['both_bars'] == 0) else 'overlap'

    def arrival(name):
        return ev[name]['in_arrive_bar']

    def cut(name):
        return ev[name]['out_cut_bar']

    order = []
    for lab, fn, deck in (
        ('out_low_cut', cut, 'bass'), ('out_mid_cut', cut, 'mids'), ('out_high_cut', cut, 'highs'),
        ('in_low_open', arrival, 'bass'), ('in_mid_open', arrival, 'mids'), ('in_high_open', arrival, 'highs'),
    ):
        b = fn(deck)
        if b is not None:
            order.append((int(b), lab))
    order.sort()

    return dict(
        n_bars=n, blend_start=int(start), blend_end=int(end), blend_bars=int(length),
        truncated=truncated, bass_mode=mode,
        bass_swap_bar=bass['swap_bar'], bass_swap_frac=bass['swap_frac'],
        bass_both_bars=bass['both_bars'], bass_both_full_bars=bass['both_full_bars'],
        fader=ev[FADER], bass=ev['bass'], mids=ev['mids'], highs=ev['highs'],
        move_order=[lab for _, lab in order],
    )


def measure_mix11_designed(meta):
    """Designed (not audio-fitted) EQ params from a mix_simple meta.json."""
    trans = meta['trans']
    decks = {d['id']: d for d in meta['decks']}
    rows = []
    for i, t in enumerate(trans):
        s, e = t['start_bar'], t['end_bar']
        X = e - s
        bs = t.get('bass_swap')
        c = None if not bs else 0.5 * (bs[0] + bs[1])
        def span(deck, key):
            pts = [p for p in ((decks[deck].get('auto') or {}).get(key) or []) if s - 0.6 <= p[0] <= e + 0.6]
            return None if len(pts) < 2 else (pts[0][0] - s, pts[-1][0] - s)
        out_lo, in_lo = span(t['a'], 'low'), span(t['b'], 'low')
        out_hi, in_hi = span(t['a'], 'high'), span(t['b'], 'high')
        out_mid = span(t['a'], 'mid'); in_mid = span(t['b'], 'mid')
        both = None
        if out_lo and in_lo:
            both = max(0.0, min(out_lo[1], in_lo[1]) - max(out_lo[0], in_lo[0]))
        h = t.get('high_bar')
        rows.append(dict(
            i=i, X=int(X), swap_w=t.get('swap_w'), swap_phrase=bool(t.get('swap_phrase')),
            bass_swap_frac=None if c is None else round((c - s) / X, 3),
            bass_swap_len=None if not bs else round(bs[1] - bs[0], 3),
            bass_both_bars=None if both is None else round(both, 3),
            bass_mode='overlap' if (both or 0) > 1 else 'cut',
            mid_used=bool(out_mid or in_mid),
            high_used=bool(out_hi or in_hi),
            high_span=None if not out_hi else round(out_hi[1] - out_hi[0], 3),
            high_ofs_from_bass=None if (h is None or c is None) else round(h - c, 3),
            high_frac=None if h is None else round((h - s) / X, 3),
            out_low=None if not out_lo else [round(v, 3) for v in out_lo],
            in_low=None if not in_lo else [round(v, 3) for v in in_lo],
            out_mid=None if not out_mid else [round(v, 3) for v in out_mid],
            in_mid=None if not in_mid else [round(v, 3) for v in in_mid],
            out_high=None if not out_hi else [round(v, 3) for v in out_hi],
            in_high=None if not in_hi else [round(v, 3) for v in in_hi],
        ))
    return rows


def _dist(xs):
    a = np.array([x for x in xs if x is not None and np.isfinite(x)], float)
    if a.size == 0:
        return dict(n=0)
    return dict(n=int(a.size), min=round(float(a.min()), 3), p25=round(float(np.percentile(a, 25)), 3),
                med=round(float(np.median(a)), 3), p75=round(float(np.percentile(a, 75)), 3),
                p95=round(float(np.percentile(a, 95)), 3), max=round(float(a.max()), 3),
                uniq=int(len(set(np.round(a, 3)))))


def summarize(rows):
    """Aggregate distributions for audit / training menus."""
    ok = [r for r in rows if r.get('ok')]
    def col(key, band=None):
        if band:
            return [(r.get(band) or {}).get(key) for r in ok]
        return [r.get(key) for r in ok]
    from collections import Counter
    mode = Counter(r.get('bass_mode') for r in ok)
    shapes = {b: Counter((r.get(b) or {}).get('out_shape') for r in ok) for b in BANDS}
    mid_used = sum(1 for r in ok if (r.get('mids') or {}).get('out_eq_early_db') is not None and
                   abs((r['mids'].get('out_eq_early_db') or 0)) >= 3)
    high_used = sum(1 for r in ok if (r.get('highs') or {}).get('out_eq_early_db') is not None and
                    abs((r['highs'].get('out_eq_early_db') or 0)) >= 3)
    mid_lag = []
    high_lag = []
    for r in ok:
        b, m, h = (r.get('bass') or {}).get('in_arrive_bar'), (r.get('mids') or {}).get('in_arrive_bar'), (r.get('highs') or {}).get('in_arrive_bar')
        if b is not None and m is not None:
            mid_lag.append(m - b)
        if b is not None and h is not None:
            high_lag.append(h - b)
    n = len(ok)
    return dict(
        n_ok=n, n_in=len(rows),
        bass_mode={k: (v, None if not n else round(v / n, 3)) for k, v in mode.items()},
        bass_swap_frac=_dist(col('bass_swap_frac')),
        bass_both_bars=_dist(col('bass_both_bars')),
        bass_both_full_bars=_dist(col('bass_both_full_bars')),
        bass_fade_3to20=_dist(col('out_fade_3to20', 'bass')),
        mid_out_cut_frac=_dist(col('out_cut_frac', 'mids')),
        high_out_cut_frac=_dist(col('out_cut_frac', 'highs')),
        mid_in_arrive_frac=_dist(col('in_arrive_frac', 'mids')),
        high_in_arrive_frac=_dist(col('in_arrive_frac', 'highs')),
        mid_minus_bass_arrive_bars=_dist(mid_lag),
        high_minus_bass_arrive_bars=_dist(high_lag),
        mid_out_eq_early_db=_dist(col('out_eq_early_db', 'mids')),
        high_out_eq_early_db=_dist(col('out_eq_early_db', 'highs')),
        mid_in_eq_early_db=_dist(col('in_eq_early_db', 'mids')),
        high_in_eq_early_db=_dist(col('in_eq_early_db', 'highs')),
        n_out_mid_eq_ge3db=mid_used, n_out_high_eq_ge3db=high_used,
        out_shape={b: dict(shapes[b]) for b in BANDS},
        truncated=sum(1 for r in ok if r.get('truncated')),
    )


def keep_id(rec, excluded):
    talk = rec.get('talkover') or {}
    if isinstance(talk, dict) and talk.get('flagged'):
        return False
    if rec['id'] in excluded:
        return False
    return True


def measure_corpus(features_dir=None, accepted_path=None, excluded=None):
    """Measure kept corpus_v2 transitions that already have deck_levels (no audio I/O)."""
    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'protrans')
    features_dir = features_dir or os.path.join(root, 'corpus_v2', 'features')
    accepted_path = accepted_path or os.path.join(root, 'corpus_v2', 'accepted.jsonl')
    if excluded is None:
        import sys
        if root not in sys.path:
            sys.path.insert(0, root)
        import pro_exclusions as E
        excluded = E.excluded_ids(force=True)
    rows = []
    for line in open(accepted_path):
        rec = json.loads(line)
        if not keep_id(rec, excluded):
            continue
        fp = rec.get('feature_path')
        path = fp if os.path.isabs(fp) else os.path.join(root, 'corpus_v2', fp)
        feat = json.load(open(path))
        dl = feat.get('deck_levels')
        m = measure_levels(dl) if dl else None
        row = dict(id=rec['id'], dj=rec.get('dj'), mix_id=rec.get('mix_id'), ok=m is not None, has_deck_levels=bool(dl))
        if m:
            row.update(m)
        rows.append(row)
    return rows


# ======================= v2: mixer-knob model (2026-11-28 chunk 2) =======================
# Identification: per bar, the deck's fader = its loudest band (relative to that band's own
# p90); each EQ knob = band - fader (<= 0). EQ knobs on a DJ mixer cut (they boost little), so
# at least one knob sits near unity each bar; that pins the 4 unknowns from 3 band curves.
KNOB_FLOOR = -40.0
BOOST_DB = 6.0      # real DJ-mixer EQ boost range (most mixers +6 dB); learned lanes may boost up to this
ALIVE_DB = -30.0
MOVE_DB = 3.0
PRE_BARS = 24.0 / 1.3793  # corpus clips start 24 s before the listed mix-in (extract.PRE)


def _med3(x):
    x = np.asarray(x, float)
    if x.size < 3:
        return x
    p = np.r_[x[:1], x, x[-1:]]
    return np.median(np.stack([p[:-2], p[1:-1], p[2:]]), axis=0)


def knob_curves(dl, start=None, end=None):
    """(fader_a, fader_b, {band: (knob_a, knob_b)}) in dB per bar, or None.
    Each band is referenced to its own level while that deck plays solo at full (outgoing: bars before the blend window,
    incoming: bars after it; like control_curves' solo calibration), so a ride-up above normal level reads as a boost."""
    if not dl or not all(b in dl for b in BANDS):
        return None
    n = int(dl.get('n_bars') or len(dl['bass']['a']))
    s0 = 2 if start is None or start < 2 else int(start); e0 = n - 2 if end is None or end > n - 2 else int(end)
    R = {}
    for b in BANDS:
        xa = np.clip(np.asarray(dl[b]['a'][:n], float), -160, 60); xb = np.clip(np.asarray(dl[b]['b'][:n], float), -160, 60)
        ra = xa - float(np.median(xa[:s0])); rb = xb - float(np.median(xb[e0:]))
        R[b] = (np.clip(_med3(ra), KNOB_FLOOR, 12), np.clip(_med3(rb), KNOB_FLOOR, 12))
    # fader = loudest band, never above the deck's solo level (0 dB). A band above its solo level while the deck plays
    # full is a knob boost (ride-up), capped at the real-mixer +BOOST_DB; two-band cuts still read as cuts.
    fa = np.fmin(np.max(np.stack([R[b][0] for b in BANDS]), axis=0), 0.0)
    fb = np.fmin(np.max(np.stack([R[b][1] for b in BANDS]), axis=0), 0.0)
    K = {b: (np.clip(R[b][0] - fa, KNOB_FLOOR, BOOST_DB), np.clip(R[b][1] - fb, KNOB_FLOOR, BOOST_DB)) for b in BANDS}
    return fa, fb, K


def _knob_move(k, alive, start, end, out):
    """start_db/end_db/centre_frac/width_frac of one knob inside [start,end) where its deck is audible."""
    idx = np.array([i for i in range(start, end) if alive[i]], int)
    if idx.size < 4:
        return None
    n3 = max(2, idx.size // 3)
    s_db = float(np.median(k[idx[:n3]])); e_db = float(np.median(k[idx[-n3:]]))
    span = max(1, end - start)
    res = dict(start_db=round(s_db, 2), end_db=round(e_db, 2), moved=False, centre_frac=None, width_frac=None)
    mv = e_db - s_db
    if abs(mv) < MOVE_DB:
        return res
    def cross(level):
        for i in idx:
            if (mv < 0 and k[i] <= level) or (mv > 0 and k[i] >= level):
                return int(i)
        return None
    c = cross(s_db + 0.5 * mv); a = cross(s_db + 0.1 * mv); z = cross(s_db + 0.9 * mv)
    if c is None:
        return res
    w = 1 if (a is None or z is None) else max(1, z - a + 1)
    res.update(moved=True, centre_frac=round((c - start) / span, 3), width_frac=round(w / span, 3))
    return res


FADER_SPAN = 24.0   # dB: the fader move is timed between 0 and -24 dB (X1 floors levels at -24 dB too)


def _fader_move(f, out, fc):
    """centre (absolute clip bar where the deck's fader passes -12 dB on its final move) and width (bars between -3 and
    -21 dB) of one channel fader. Final move = after the last bar on the far side, so an early dip/return is ignored."""
    f = np.clip(np.asarray(f, float), -FADER_SPAN, 0.0); n = len(f)
    def last_cross(level):
        if out:  # last bar still above the level, +1 = where it goes below for good
            up = np.where(f > level)[0]
            return None if not up.size or up[-1] >= n - 1 else int(up[-1] + 1)
        dn = np.where(f < level)[0]
        return None if not dn.size or dn[-1] >= n - 1 else int(dn[-1] + 1)
    c = last_cross(-FADER_SPAN / 2)
    if c is None:
        return None
    a, z = last_cross(-FADER_SPAN / 8), last_cross(-FADER_SPAN * 7 / 8)
    w = 1.0 if a is None or z is None else float(max(1, abs(z - a) + 1))
    # hold = the deck's level between the fader cross and its final move (outgoing tail / incoming pre-level)
    seg = f[fc:max(fc + 1, (a if a is not None else c))] if out else f[(z if z is not None else c):max(fc, 1)]
    hold = float(np.median(seg)) if fc is not None and seg.size else np.nan
    return dict(centre=c, width=w, hold=round(hold, 2) if hold == hold else None)


def measure_knobs(dl):
    """Per-band, per-deck knob moves + the bass overlap mode, in the blend window measure_levels uses."""
    base = measure_levels(dl)
    kc = None if base is None else knob_curves(dl, base['blend_start'], base['blend_end'])
    if base is None or kc is None:
        return None
    fa, fb, K = kc
    s, e = base['blend_start'], base['blend_end']
    q = quality(dl)  # v3: handoffs + separation gate; timing anchored on the pro's own fader cross
    out = dict(blend_start=s, blend_end=e, blend_bars=base['blend_bars'], truncated=base['truncated'], q=q,
               bass_mode=base['bass_mode'], bass_both_full_frac=round(base['bass_both_full_bars'] / max(1, base['blend_bars']), 3),
               bass_swap_frac=base['bass_swap_frac'])
    for b in BANDS:
        ka, kb = K[b]
        out[b] = dict(out=_knob_move(ka, fa > ALIVE_DB, s, e, True), inn=_knob_move(kb, fb > ALIVE_DB, s, e, False))
    _fc = q.get('fader_cross')
    out['fader'] = None if _fc is None else dict(out=_fader_move(fa, True, _fc), inn=_fader_move(fb, False, _fc))
    order = []
    for b in BANDS:
        for side in ('out', 'inn'):
            m = out[b][side]
            if m and m['moved']:
                order.append((m['centre_frac'], f'{side}_{b}'))
    out['knob_order'] = [lab for _, lab in sorted(order)]
    return out


# ---- parameter vector: what the picker learns per pair ----
PARAMS = []  # filled below: (band, side, field)
for _b in BANDS:
    for _s in ('out', 'inn'):
        for _f in ('start_db', 'end_db', 'centre_rel', 'width_bars'):  # v3: centre in bars from the fader cross, width in bars
            PARAMS.append((_b, _s, _f))
for _s in ('out', 'inn'):  # v3: the two channel faders, learned like the knobs (timing from the fader cross, speed in bars)
    for _f in ('hold_db', 'centre_rel', 'width_bars'):
        PARAMS.append(('fader', _s, _f))
PARAMS.append(('bass', 'pair', 'swap_vs_fader'))   # v3: bass handoff bar minus the fader-cross bar (change-point measure)
PARAMS.append(('bass', 'pair', 'both_full_bars'))


def param_vec(k):
    """Fixed-length vector (v3). Timing in bars from the pro's fader cross; NaN where the gate did not observe it.
    A knob that does not move gets centre 0 (at the cross) / width 0 (its start==end level carries it)."""
    q = k.get('q') or {}; fc = q.get('fader_cross'); L = float(k['blend_bars'])
    v = []
    for b, s, f in PARAMS:
        if s == 'pair':
            if f == 'swap_vs_fader':
                x = None if fc is None or q.get('bass_swap') is None else q['bass_swap'] - fc
            else:
                x = None if k.get('bass_both_full_frac') is None else k['bass_both_full_frac'] * L
            v.append(np.nan if x is None else float(x)); continue
        m = (k.get(b) or {}).get(s)
        if not m:
            v.append(np.nan); continue
        if b == 'fader':
            x = m['hold'] if f == 'hold_db' else (m['centre'] - fc if f == 'centre_rel' else m['width'])
            v.append(np.nan if x is None else float(x)); continue
        if f in ('start_db', 'end_db'):
            v.append(float(m[f]))
        elif not m['moved']:
            v.append(0.0)
        elif f == 'centre_rel':
            v.append(np.nan if fc is None else float(k['blend_start'] + m['centre_frac'] * L - fc))
        else:
            v.append(float(m['width_frac'] * L))
    return np.array(v, float)


# ---- pair features: same function on the corpus (pro window) and live (planned window) ----
SECN = ('intro', 'build', 'drop', 'breakdown', 'outro')


LIVE_KEYS = ('drop1', 'drops', 'outro_start', 'intro_end', 'music_end', 'n_bars')  # computed the same way on the corpus and live


def _sec_at(s, bar):
    """section from drops / drop1 / outro_start only: the live engine's sections.get has no 'phases'."""
    s = s or {}
    if any(d[0] <= bar < d[1] for d in (s.get('drops') or [])):
        return 'drop'
    if bar >= (s.get('outro_start') or 1e9):
        return 'outro'
    if bar < (s.get('drop1') or 0):
        return 'intro' if bar < (s.get('intro_end') or 0) else 'build'
    return 'breakdown'


def pair_feats(sa, sb, a0, b0, X):
    """a0/b0 = source bars where the blend window starts on each deck; X = window bars. Uses LIVE_KEYS only."""
    X = float(max(1, X)); f = [X]
    for s, z in ((sa, a0), (sb, b0)):
        s = s or {}; n = float(s.get('music_end') or s.get('n_bars') or 0) or np.nan
        secs = [_sec_at(s, z + q * X) for q in (0, 0.25, 0.5, 0.75, 1.0)]
        f += [SECN.index(x) for x in secs]
        f += [sum(_sec_at(s, z + k) == nm for k in range(int(X))) / X for nm in SECN]
        d1 = float(s.get('drop1') or 0)
        f += [z / n if n == n else np.nan, (n - z - X) if n == n else np.nan, z - d1, float(s.get('intro_end') or 0),
              float(len(s.get('drops') or [])), (float(s.get('outro_start')) - z) if s.get('outro_start') is not None else np.nan]
    return np.array(f, float)


def corpus_rows(features_dir=None, accepted_path=None, excluded=None):
    """(id, dj, pair_feats, knob measure) for kept, non-truncated corpus transitions."""
    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'protrans')
    features_dir = features_dir or os.path.join(root, 'corpus_v2', 'features')
    accepted_path = accepted_path or os.path.join(root, 'corpus_v2', 'accepted.jsonl')
    if excluded is None:
        import sys
        if root not in sys.path:
            sys.path.insert(0, root)
        import pro_exclusions as E
        excluded = E.excluded_ids(force=True)
    out = []
    for line in open(accepted_path):
        rec = json.loads(line)
        if not keep_id(rec, excluded):
            continue
        fp = rec['feature_path']; feat = json.load(open(fp if os.path.isabs(fp) else os.path.join(root, 'corpus_v2', fp)))
        dl = feat.get('deck_levels'); k = measure_knobs(dl) if dl else None
        pd = feat.get('pro_decision') or {}
        ob, ib = pd.get('outgoing_exit_bar'), pd.get('incoming_cue_bar')
        if k is None or k['truncated'] or ob is None or ib is None or not k['q']['ok']:
            continue  # v3: only blends whose handoff is clearly observed and whose deck separation passes quality()
        sa = (feat.get('track_a') or {}).get('sections') or {}; sb = (feat.get('track_b') or {}).get('sections') or {}
        off = k['blend_start'] - PRE_BARS
        out.append(dict(id=rec['id'], dj=rec.get('dj'), mix_id=rec.get('mix_id'),
                        x=pair_feats(sa, sb, ob + off, ib + off, k['blend_bars']), k=k))
    return out


# ======================= live: choose per-pair knob curves, build lanes =======================
class BandEqError(RuntimeError):
    """Raised (never swallowed) when BAND_EQ is on and a curve cannot be produced."""


_PACK_ROOT = os.path.join(os.path.dirname(os.path.realpath(__file__)), '..', 'protrans', 'replica', 'band_eq')  # realpath: the st_pin shadow src2 symlinks this file
PACK_V3_DIR = os.path.join(_PACK_ROOT, 'pack')  # 8-template pack; kept — 16-bar v3 still beats v4+in-bass on hf / v2
PACK_DIR = os.path.join(_PACK_ROOT, 'pack_v4')  # default after 2026-11-29 promotion
PACK_V5_ADAPTIVE_DIR = os.path.join(_PACK_ROOT, 'pack_v5_adaptive')  # issue #27 candidate; off by default
_PK = {}


def pack_dir(dest=None, env=None):
    """Resolve the BAND_EQ pack path. Live default is pack_v4.

    BAND_EQ_PACK always wins. BAND_EQ_ADAPTIVE=1 selects pack_v5_adaptive.
    Otherwise pack_v4. Missing dest is the caller's problem at pack() load time.
    """
    e = env if env is not None else os.environ
    if dest:
        return dest
    if e.get('BAND_EQ_PACK'):
        return e.get('BAND_EQ_PACK')
    if _on(e.get('BAND_EQ_ADAPTIVE')):
        return PACK_V5_ADAPTIVE_DIR
    return PACK_DIR


def pack(dest=None):
    dest = pack_dir(dest)
    if dest not in _PK:
        pj = os.path.join(dest, 'pack.json')
        if not os.path.exists(pj):
            raise BandEqError(f'BAND_EQ on but no pack at {pj} (run protrans/replica/band_eq/fit.py)')
        import lightgbm as lgb
        P = json.load(open(pj))
        if P.get('kind') == 'pyfunc':   # DJ-49 hill-climb port: pickled pro-only curve function (hillclimb_post/port.py); no refiners
            import cloudpickle
            P['_fn'] = cloudpickle.load(open(os.path.join(dest, P['fn']), 'rb')); P['_ref'] = {}; _PK[dest] = P
            return P
        if P.get('kind') == 'length':  # v4: length-aware pro medians (+ refiners), no templates
            P['_L'] = np.array(P['pro_L'], float); P['_V'] = np.array([[np.nan if v is None else v for v in r] for r in P['pro_V']], float)
        else:
            P['_clf'] = lgb.Booster(model_file=os.path.join(dest, 'template_clf.txt'))
        P['_ref'] = {j: lgb.Booster(model_file=os.path.join(dest, f'ref_{j}.txt')) for j, r in enumerate(P['refine']) if r}
        _PK[dest] = P
    return _PK[dest]


def wmedian(v, L, x, h):
    """pro median of v weighted by a Gaussian in blend length around x (bandwidth h bars; None/inf = plain median)."""
    v = np.asarray(v, float); L = np.asarray(L, float); ok = ~np.isnan(v); v, L = v[ok], L[ok]
    if not v.size:
        raise BandEqError('no pro values for a parameter')
    w = np.ones_like(v) if h is None or not np.isfinite(h) else np.exp(-0.5 * ((L - x) / h) ** 2)
    if w.sum() < 1e-6:
        raise BandEqError(f'no pro blends near length {x} (h={h})')
    o = np.argsort(v); c = np.cumsum(w[o]); return float(v[o][np.searchsorted(c, 0.5 * c[-1])])


def template_scores(x, P=None):
    P = P or pack(); K = P['K']; rate = np.array(P['rates'])
    q = np.asarray(P['_clf'].predict(x[None, :]), float).reshape(-1)[:K]
    L = P['temperature'] * np.log(q + 1e-9) + (1 - P['temperature']) * np.log(rate + 1e-9)
    return L - L.max()


def usage_price(k, usage, rate):
    """nats charged when taking template k would push this run's share of k above its pro rate (no option overused)."""
    # run-level multinomial deviance of template k after taking it: count * ln(share / pro rate), only above the rate
    n = sum(usage.values()) + 1; c = usage.get(k, 0) + 1; share = c / n
    return c * max(0.0, math.log(share / max(rate[k], 1e-6))) if n >= 3 else 0.0


def choose(sa, sb, a0, b0, X, usage=None, P=None):
    """Per-pair knob parameters. usage: {template: count} for this run (updated in place)."""
    P = P or pack(); usage = {} if usage is None else usage
    x = pair_feats(sa, sb, a0, b0, X)
    if x.shape[0] != P['n_feat']:
        raise BandEqError(f'pair feature size {x.shape[0]} != pack {P["n_feat"]}')
    if P.get('kind') == 'pyfunc':
        if highs_ovl_on():
            raise BandEqError('BAND_EQ_HIGHS_OVL is fitted for pack_v4; a pyfunc pack predicts highs.out.end_db itself')
        return _choose_pyfunc(x, float(X), P)
    if P.get('kind') == 'length':
        c = _choose_len(x, float(X), P)
        if highs_ovl_on():
            c['params'][HIGHS_OVL_PARAM] = highs_ovl_value(x, X); c['highs_ovl'] = True
        return c
    if highs_ovl_on():
        raise BandEqError('BAND_EQ_HIGHS_OVL is fitted for the length pack (pack_v4); this pack is template-based')
    rate = np.array(P['rates']); S = template_scores(x, P)
    adj = np.array([S[k] - usage_price(k, usage, rate) for k in range(P['K'])])
    order = [int(k) for k in np.argsort(-adj, kind='stable')]; k = order[0]
    F = np.r_[x, np.eye(P['K'])[k]]; lo, hi = np.array(P['p5']), np.array(P['p95'])
    vals = {}
    for j, name in enumerate(P['params']):
        src = P['source'][j]
        v = float(P['_ref'][j].predict(F[None, :])[0]) if src == 'refiner' else float(P['centroids'][k][j]) if src == 'template' else float(P['pro_median'][j])
        if not np.isfinite(v):
            raise BandEqError(f'{name} not finite for pair')
        vals[name] = float(np.clip(v, lo[j], hi[j]))
    usage[k] = usage.get(k, 0) + 1
    return dict(template=k, score=round(float(S[k]), 3), usage_price=round(float(S[k] - adj[k]), 3),
                ranked=[dict(template=int(t), adj=round(float(adj[t]), 3)) for t in order], params=vals)


def pair_class(x):
    """'dd' when both decks sit in a drop at the window middle (pair_feats section codes), else 'other'. Live == corpus."""
    return 'dd' if (SECN[int(x[3])] == 'drop' and SECN[int(x[19])] == 'drop') else 'other'


# BAND_EQ_HIGHS_OVL (2026-12-02, issue #61; rollback BAND_EQ_HIGHS_OVL_OFF=1). highs.out.end_db comes from the pro outgoing
# highs knob measured WHILE BOTH DECKS PLAY (protrans/replica/band_eq/fit_highs_ovl.py -> pack_v4/highs_ovl.json), not
# pack_v4's end-of-blend value (a deck-separation leak once the pro fader is down: +5.3 dB median at 12-20 bars vs ~0 dB).
# Length kernel (+ pair class when CV picks it), learned. Only this one parameter changes; bass/mids/fader curves are pack_v4.
HIGHS_OVL_PATH = os.path.join(PACK_DIR, 'highs_ovl.json')
HIGHS_OVL_PARAM = 'highs.out.end_db'
_HOVL = {}


def highs_ovl_on(env=None):
    e = env if env is not None else os.environ
    return _on(e.get('BAND_EQ_HIGHS_OVL')) and not _on(e.get('BAND_EQ_HIGHS_OVL_OFF'))


def highs_ovl_table(path=None):
    path = path or HIGHS_OVL_PATH
    if path not in _HOVL:
        if not os.path.exists(path):
            raise BandEqError(f'BAND_EQ_HIGHS_OVL on but no table at {path} (run protrans/replica/band_eq/fit_highs_ovl.py)')
        T = json.load(open(path))
        T['_L'] = np.array([r['L'] for r in T['rows']], float); T['_V'] = np.array([r['v'] for r in T['rows']], float)
        T['_C'] = np.array([r['cls'] for r in T['rows']])
        _HOVL[path] = T
    return _HOVL[path]


def highs_ovl_value(x, X, T=None):
    T = T or highs_ovl_table(); h = T['h'] if T['h'] is not None else float('inf')
    m = (T['_C'] == pair_class(x)) if T['by_class'] else np.ones(len(T['_V']), bool)
    return float(np.clip(wmedian(T['_V'][m], T['_L'][m], float(X), h), T['p5'], T['p95']))


def pack_version(P=None, env=None):
    """Pack version + active parameter overrides: a joint BAND_EQ_PICK record must come from the same override set."""
    P = P or pack()
    return P['version'] + ('+highs_ovl' if highs_ovl_on(env) else '')


def _choose_pyfunc(x, X, P):
    """DJ-49 port: the climb's fit_curves function -> 32 params; a NaN param takes the pack's pro median at this length (the grader's
    own rule for NaN), reported in 'nan_params'; then clipped to the pro p5..p95 like v4."""
    lo, hi = np.array(P['p5']), np.array(P['p95'])
    v = np.asarray(P['_fn'](x[None, :].astype(float), np.array([float(X)])), float).reshape(-1)
    if v.shape[0] != len(P['params']):
        raise BandEqError(f'pyfunc pack returned {v.shape[0]} params, want {len(P["params"])}')
    nanp = [P['params'][j] for j in range(len(v)) if not np.isfinite(v[j])]
    for j in range(len(v)):
        if not np.isfinite(v[j]):
            v[j] = wmedian(np.array(P['pro_V'], float)[:, j], P['pro_L'], X, None)
    vals = {name: float(np.clip(v[j], lo[j], hi[j])) for j, name in enumerate(P['params'])}
    return dict(template=None, score=0.0, usage_price=0.0, ranked=[], params=vals, nan_params=nanp)


def _choose_len(x, X, P):
    """v4: each parameter = pro median weighted by blend length around X (CV-chosen bandwidth), or a per-pair refiner where it won."""
    lo, hi = np.array(P['p5']), np.array(P['p95']); vals = {}
    for j, name in enumerate(P['params']):
        v = float(P['_ref'][j].predict(x[None, :])[0]) if P['refine'][j] else wmedian(P['_V'][:, j], P['_L'], X, P['h'][j])
        if not np.isfinite(v):
            raise BandEqError(f'{name} not finite for pair')
        vals[name] = float(np.clip(v, lo[j], hi[j]))
    return dict(template=None, score=0.0, usage_price=0.0, ranked=[], params=vals)


def _knob_db(t, s_db, e_db, c, w):
    """raised-cosine knob move from s_db to e_db centred at c (bars) over w bars."""
    u = np.clip((t - (c - w / 2)) / max(w, 1e-6), 0, 1)
    return s_db + (e_db - s_db) * (1 - np.cos(np.pi * u)) / 2


LANE = {'bass': 'low', 'mids': 'mid', 'highs': 'high'}
MIN_W = 1.0          # bars: a knob turn shorter than one bar steps > 0.25 per 1/16 bar (X1 smoothness)
STEP = 0.25          # lane points every quarter bar



# Incoming source bass entry (2026-11-29). Live and corpus use the same detector:
# first sustained bars at the track's own loud lows (80th percentile of the whole
# track's <150 Hz bar energy — the same body idea sections.py uses for drops).
# Not a hand-coded dB gap. Cut delay after a mid-window entry is 0 (pro median of
# max(0, swap - entry)); the learned overlap is bass.pair.both_full_bars.
IN_BASS_HOLD = 2
IN_BASS_PAST = 8          # bars after the window still count (drop just past the end)
IN_BASS_BODY_PCT = 80
IN_BASS_DELAY = 0.0       # learned: median extra delay after entry, floored at 0
# BAND_EQ_NEVER_RIDE (2026-11-30 midnight research, OFF by default): when the incoming source bass never reaches body in
# the window (+IN_BASS_PAST), pros keep the outgoing lows up and let them leave with the outgoing channel fader.
# Learned on 50 st-backed corpus_v2 pro blends classed 'never' by this same detector (protrans/research_1130/measure_never_pro.py):
# median (outgoing bass gone bar - outgoing fader gone bar) = +1.0 bar (IQR -0.75..+1.75); 'first' blends: -1.0 (IQR -5..0).
NEVER_RIDE_DELTA = 1.0
# BAND_EQ_LATE_HANDOFF (2026-12-01 midnight research, OFF by default): when the incoming source bass never reaches body in
# the window, pros hand the low end over LATE: the whole outgoing exit (channel fader + its lows) slides later in the window.
# Learned on the same 185 st-backed corpus_v2 pro blends (protrans/research_1201/measure_late_handoff.py):
# outgoing fader gone, as a fraction of the blend: 'never' median 0.674 (n=50, IQR 0.41..0.92, boot CI [0.50, 0.89])
# vs 'first' 0.486 (n=111); Mann-Whitney p=0.053. Practitioner rule (SetFlow, "How to Do a Bass Swap", 2026-10-25): "If the
# new track has no bass until its drop, keep the old bass on and swap on the drop." Never moves anything earlier.
LATE_HANDOFF_FRAC = 0.674


def never_ride_on(env=None):
    e = env if env is not None else os.environ
    return _on(e.get('BAND_EQ_NEVER_RIDE'))


def late_handoff_on(env=None):
    e = env if env is not None else os.environ
    return _on(e.get('BAND_EQ_LATE_HANDOFF'))


def late_handoff_summary(plan, flag_on=False):
    """How many never-class blends the flag actually moved vs no-oped.

    `plan` is apply_engine's per-blend lane map (or a list of the same lane dicts).
    A silent 0-move run is how the 2026-12-01 eval looked like a real A/B: the flag
    reached both engines and classed never windows, but pack_v4's outgoing fader
    was already gone at or after LATE_HANDOFF_FRAC of the window on every pair.
    """
    never = moved = noop = 0
    rows = plan.values() if isinstance(plan, dict) else plan
    for L in rows:
        if not L:
            continue
        if (L.get('in_bass') or {}).get('kind') == 'never':
            never += 1
        a = L.get('cut_anchor')
        if a == 'late_handoff':
            moved += 1
        elif a == 'late_handoff_noop':
            noop += 1
    return dict(flag_on=bool(flag_on), never=never, moved=moved, noop=noop)


def warn_late_handoff(stats, file=None):
    """Always log counts when the flag is on; WARNING if it moved nothing.

    With BAND_EQ_LATE_HANDOFF_STRICT=1, a never>0 and moved==0 run is an error
    so an eval cannot quietly report identical scores as a measured A/B.
    """
    if not stats or not stats.get('flag_on'):
        return None
    file = sys.stderr if file is None else file
    never, moved, noop = stats.get('never', 0), stats.get('moved', 0), stats.get('noop', 0)
    if never and moved == 0:
        msg = (f'BAND_EQ_LATE_HANDOFF WARNING: flag is on but moved 0 blends '
               f'(never={never} noop={noop}). The {LATE_HANDOFF_FRAC} floor did not '
               'slide any outgoing exit — this run cannot measure the idea. '
               'Do not treat identical scores as a real A/B.')
    else:
        msg = f'BAND_EQ_LATE_HANDOFF: never={never} moved={moved} noop={noop}'
    print(msg, file=file)
    if never and moved == 0 and _on(os.environ.get('BAND_EQ_LATE_HANDOFF_STRICT')):
        raise BandEqError(msg)
    return msg


def source_bass_entry(lo, start, end, hold=IN_BASS_HOLD, past=IN_BASS_PAST, body_pct=IN_BASS_BODY_PCT):
    """First source bar in [start, end+past] where `hold` consecutive bars sit at the
    track's own loud lows. Returns (bar, kind) with kind 'already' | 'first' | 'never'
    (bar is None when never)."""
    lo = np.asarray(lo, float)
    n = len(lo)
    if n < 8:
        raise BandEqError('incoming source lows are too short to find a bass entry')
    fin = lo[np.isfinite(lo)]
    if fin.size < 8:
        raise BandEqError('incoming source lows have too few finite bars to find a bass entry')
    start = int(np.floor(max(0, start)))
    end = int(np.ceil(end))
    hi = min(n, max(start + hold, end + past))
    if hi - start < hold:
        return None, 'never'
    body = float(np.percentile(fin, body_pct))

    def at_body(k):
        sl = lo[k:k + hold]
        sl = sl[np.isfinite(sl)]
        return sl.size >= hold and float(np.min(sl)) >= body

    if at_body(start):
        return float(start), 'already'
    for k in range(start, hi - hold + 1):
        if at_body(k):
            return float(k), 'first'
    return None, 'never'


def incoming_bass_in_blend(deck, lo, s, X, hold=IN_BASS_HOLD, past=IN_BASS_PAST):
    """Where the incoming source bass enters, in bars from the blend start.
    Walks the incoming deck's full_map so loops stay correct. Raises if lows are missing."""
    if lo is None:
        raise BandEqError(f"{deck.get('id')}: BAND_EQ needs per-bar incoming source lows")
    lo = np.asarray(lo, float)
    if lo.size < 8 or np.isfinite(lo).sum() < 8:
        raise BandEqError(f"{deck.get('id')}: incoming source lows are too short or empty")
    n = int(np.ceil(X + past)) + 1
    src = []
    for i in range(n):
        try:
            src.append(_src_bar(deck, s + i))
        except BandEqError:
            if i == 0:
                raise
            break
    if len(src) < hold + 1:
        raise BandEqError(f"{deck.get('id')}: blend map is too short to find a bass entry")
    # body from the whole source track; search along the mapped mix bars
    fin = lo[np.isfinite(lo)]
    body = float(np.percentile(fin, IN_BASS_BODY_PCT))

    def mapped_at_body(i0):
        vals = []
        for j in range(hold):
            if i0 + j >= len(src):
                return False
            sb = src[i0 + j]
            if sb is None or not np.isfinite(sb):
                return False
            k = int(np.floor(sb))
            if not 0 <= k < len(lo) or not np.isfinite(lo[k]):
                return False
            vals.append(float(lo[k]))
        return min(vals) >= body

    if mapped_at_body(0):
        return dict(kind='already', at=0.0, src_bar=float(src[0]))
    for i in range(0, len(src) - hold + 1):
        if mapped_at_body(i):
            return dict(kind='first', at=float(i), src_bar=float(src[i]))
    return dict(kind='never', at=None, src_bar=None)


def build_lanes(params, s, X, xc, in_bass=None, never_ride=False, late_handoff=False):
    """{'out': {lane: pts}, 'in': {lane: pts}} for one blend starting at mix bar s, X bars long.
    Knobs are gains relative to the deck's fader (the crossfader stays separate), -40 dB (kill) .. +BOOST_DB. Lanes start (outgoing) and end (incoming)
    at unity so the deck is untouched outside its blends; the bass keeps an overlap around the learned swap (no bass hole).
    in_bass: result of incoming_bass_in_blend (kind already|first|never). A mid-window 'first' entry
    re-anchors the outgoing bass cut on that entry (plus IN_BASS_DELAY and both_full_bars). already/never
    keep the fader-cross anchor and are logged; in_bass is required by apply_engine (no silent skip)."""
    if X < 4:
        raise BandEqError(f'blend of {X} bars is too short for knob curves')
    if never_ride and late_handoff:
        raise BandEqError('BAND_EQ_NEVER_RIDE and BAND_EQ_LATE_HANDOFF both move the outgoing lows on never blends: pick one')
    p = params; t = np.arange(0, X + 1e-9, STEP)
    if not 0 <= xc <= X:
        raise BandEqError(f'crossfader cross {xc} outside the {X}-bar blend')
    sw = float(np.clip(xc + p['bass.pair.swap_vs_fader'], 0.5, X - 0.5))  # xc = this blend's crossfader cross (bars from s)
    cut_anchor = 'fader_cross'
    if in_bass is not None and in_bass.get('kind') == 'first' and in_bass.get('at') is not None:
        sw = float(np.clip(float(in_bass['at']) + IN_BASS_DELAY, 0.5, X - 0.5))
        cut_anchor = 'in_bass'
    at = lambda rel, w: float(np.clip(xc + rel, w / 2, X - w / 2))
    out, inn = {}, {}
    bass_cut = [round(float(s + sw - 1.0), 3), round(float(s + sw + 1.0), 3)]
    for b in BANDS:
        g = lambda f: p[f'{b}.{f}']
        ow, iw = min(X / 2, max(MIN_W, g('out.width_bars'))), min(X / 2, max(MIN_W, g('inn.width_bars')))
        oc, ic = at(g('out.centre_rel'), ow), at(g('inn.centre_rel'), iw)
        if b == 'bass':  # incoming lows fully open by the learned swap; outgoing lows stay full for the learned overlap, then turn
            ov = p['bass.pair.both_full_bars']
            ic = max(iw / 2, min(ic, sw - iw / 2))
            oc = min(max(oc, sw + ov + ow / 2), X - ow / 2)
            bass_cut = [round(float(s + oc - ow / 2), 3), round(float(s + oc + ow / 2), 3)]
        o = _knob_db(t, 0.0, g('out.start_db'), MIN_W / 2, MIN_W) + _knob_db(t, 0.0, g('out.end_db') - g('out.start_db'), oc, ow)
        i = _knob_db(t, g('inn.start_db'), g('inn.end_db'), ic, iw)
        i = i + _knob_db(t, 0.0, -g('inn.end_db'), X - MIN_W / 2, MIN_W)  # back to unity by the blend end
        o, i = np.fmin(o, BOOST_DB), np.fmin(i, BOOST_DB)
        lin = lambda d: np.where(d <= KNOB_FLOOR + 0.1, 0.0, 10 ** (d / 20))
        out[LANE[b]] = [[round(float(s + a), 4), round(float(v), 5)] for a, v in zip(t, lin(o))]
        inn[LANE[b]] = [[round(float(s + a), 4), round(float(v), 5)] for a, v in zip(t, lin(i))]
    out['gain'], inn['gain'], fx = fader_lanes(p, s, X, xc, t)
    if late_handoff and in_bass is not None and in_bass.get('kind') == 'never':
        # later handoff: the outgoing fader is gone no earlier than LATE_HANDOFF_FRAC of the window (pro 'never' median);
        # the outgoing lows cut slides by the same delta so the learned bass-vs-fader relation is kept. Never earlier.
        og, _ig, fx2 = fader_lanes(p, s, X, xc, t, out_gone_min=LATE_HANDOFF_FRAC * X)
        delta = float(fx2['out']['centre'] - fx['out']['centre'])
        if delta < -1e-6:
            raise BandEqError(f'BAND_EQ_LATE_HANDOFF moved the outgoing fader earlier ({delta:.3f} bars)')
        g = lambda f: p[f'bass.{f}']
        ow = min(X / 2, max(MIN_W, g('out.width_bars')))
        oc_old = min(max(at(g('out.centre_rel'), ow), sw + p['bass.pair.both_full_bars'] + ow / 2), X - ow / 2)
        oc = float(np.clip(oc_old + delta, oc_old, X - ow / 2))
        if delta > 1e-6:
            out['gain'], fx = og, fx2
            o = _knob_db(t, 0.0, g('out.start_db'), MIN_W / 2, MIN_W) + _knob_db(t, 0.0, g('out.end_db') - g('out.start_db'), oc, ow)
            o = np.fmin(o, BOOST_DB)
            lin = lambda d: np.where(d <= KNOB_FLOOR + 0.1, 0.0, 10 ** (d / 20))
            out[LANE['bass']] = [[round(float(s + a), 4), round(float(v), 5)] for a, v in zip(t, lin(o))]
            bass_cut = [round(float(s + oc - ow / 2), 3), round(float(s + oc + ow / 2), 3)]
        fx['out']['late_handoff_delta'] = round(max(delta, 0.0), 3)
        cut_anchor = 'late_handoff' if delta > 1e-6 else 'late_handoff_noop'
    if never_ride and in_bass is not None and in_bass.get('kind') == 'never':
        # outgoing lows ride the outgoing fader out: the knob finishes its cut NEVER_RIDE_DELTA bars after the fader is gone
        # (REL_OFF, the pro 'gone' line). Never moved earlier than the learned cut. No fallback: a fader that never
        # reaches REL_OFF inside the window is an error.
        ga = np.array([q[1] for q in out['gain']]); gdb = 20 * np.log10(np.maximum(ga, 1e-9))
        k = np.nonzero((t >= xc) & (gdb <= REL_OFF))[0]
        if not k.size:
            raise BandEqError('BAND_EQ_NEVER_RIDE: outgoing fader never reaches the gone line inside the blend')
        f_gone = float(t[k[0]])
        g = lambda f: p[f'bass.{f}']
        ow = min(X / 2, max(MIN_W, g('out.width_bars')))
        oc_old = min(max(at(g('out.centre_rel'), ow), sw + p['bass.pair.both_full_bars'] + ow / 2), X - ow / 2)
        oc = float(np.clip(f_gone + NEVER_RIDE_DELTA - ow / 2, oc_old, X - ow / 2))
        o = _knob_db(t, 0.0, g('out.start_db'), MIN_W / 2, MIN_W) + _knob_db(t, 0.0, g('out.end_db') - g('out.start_db'), oc, ow)
        o = np.fmin(o, BOOST_DB)
        lin = lambda d: np.where(d <= KNOB_FLOOR + 0.1, 0.0, 10 ** (d / 20))
        out[LANE['bass']] = [[round(float(s + a), 4), round(float(v), 5)] for a, v in zip(t, lin(o))]
        bass_cut = [round(float(s + oc - ow / 2), 3), round(float(s + oc + ow / 2), 3)]
        cut_anchor = 'never_ride' if oc > oc_old + 1e-6 else 'never_ride_noop'
    for side in (out, inn):
        for k, pts in side.items():
            if not all(np.isfinite(v) for _, v in pts):
                raise BandEqError(f'non-finite {k} lane')
    return dict(out=out, inn=inn, fader=fx, cut_anchor=cut_anchor, in_bass=in_bass, bass_cut=bass_cut)


# issue #51: do not stretch learned fader widths to a 3 dB/bar or 3 dB/beat cap.
# 83.2% of measured pro outgoing faders in pack_v4 (268/322) dump in <= 1 bar (~4.5 dB/beat on the -3..-21 dB span).


def fader_lanes(p, s, X, xc, t, out_gone_min=None):
    """learned channel faders: outgoing 0 dB -> -24 dB -> off, incoming off -> -24 dB -> 0 dB, raised cosine in dB centred
    at xc + centre_rel. Learned width is honoured (clipped only so the move fits in the window)."""
    rec = {}
    def one(side):
        w0 = p[f'fader.{side}.width_bars']
        hold = float(np.clip(p[f'fader.{side}.hold_db'], -FADER_SPAN / 2, 0.0))
        wcap = max(2.0, X - 2.0)
        w = min(max(float(w0), 1.0), wcap)
        w1 = 1.0  # stage-1 at the cross: 0 dB <-> hold, one bar (pro median dump)
        lo, hi = (xc + w1 / 2 + w / 2, X - w / 2 - 1.0) if side == 'out' else (w / 2 + 1.0, xc - w1 / 2 - w / 2)
        merged = lo > hi
        if merged:  # no room for a hold between the stage-1 move at the cross and the final move: one 24 dB move
            hold = 0.0
            lo, hi = (w / 2, X - w / 2 - 1.0) if side == 'out' else (w / 2 + 1.0, X - w / 2)
        if lo > hi:
            hold = 0.0; merged = True
            lo, hi = (w / 2, X - w / 2 - 1.0) if side == 'out' else (w / 2 + 1.0, X - w / 2)
        c = float(np.clip(xc + p[f'fader.{side}.centre_rel'], lo, hi))
        if side == 'out' and out_gone_min is not None:  # BAND_EQ_LATE_HANDOFF: final move ends no earlier than out_gone_min
            c = max(c, min(float(out_gone_min) - w / 2, hi))
        rec[side] = dict(hold_db=round(hold, 2), centre=round(c, 3), width=round(w, 3), stretched=bool(w > w0 + 1e-9),
                         learned_width=round(w0, 3), merged=merged)
        k = FADER_SPAN + hold   # remaining dB from hold down to the -24 dB floor
        if side == 'out':
            db = _knob_db(t, 0.0, hold, float(np.clip(xc, w1 / 2, X)), w1) + _knob_db(t, 0.0, -k, c, w)
            g = 10 ** (db / 20)
            g = np.where(t >= c + w / 2, np.interp(t, [c + w / 2, c + w / 2 + 1.0], [10 ** (-FADER_SPAN / 20), 0.0]), g)
        else:
            db = _knob_db(t, -FADER_SPAN, hold, c, w) + _knob_db(t, 0.0, -hold, float(np.clip(xc, 0, X - w1 / 2)), w1)
            g = 10 ** (db / 20)
            g = np.where(t <= c - w / 2, np.interp(t, [c - w / 2 - 1.0, c - w / 2], [0.0, 10 ** (-FADER_SPAN / 20)]), g)
        return [[round(float(s + a_), 4), round(float(v), 5)] for a_, v in zip(t, g)]
    o, i = one('out'), one('inn')
    return o, i, rec


# ======================= default engine hook (src2/mix_simple.py) =======================
CONFLICT_FLAGS = ('BASS_WAIT', 'PRO_FADE',   # other lane writers
                  'EARLY_EXIT', 'LEVEL_COMP', 'TAIL_SHALLOW', 'SNAP_IN')  # other gain (fader) writers (research flags: raise)
SUPERSEDES = ('TAIL_EXIT',)  # the default's hand-coded outgoing tail (rules.json TAIL_EXIT=6): replaced by the learned
# outgoing fader when BAND_EQ is on; mix_simple skips it and the run record lists it (BAND_EQ_OFF=1 keeps it as before)  # other lane writers: never mix two EQ systems silently


def _src_bar(deck, mix_bar):
    k = int(round(mix_bar - deck['start_bar']))
    if not 0 <= k < len(deck['full_map']):
        raise BandEqError(f"{deck['id']}: mix bar {mix_bar} outside its map")
    v = deck['full_map'][k]
    return float(v[0] if isinstance(v, (list, tuple)) else v)


def xcross(t):
    """bars from the blend start where this blend's crossfader crosses (equal-power x = 0.5); the learned knob timing is
    anchored here, as the pro's is anchored on their own fader cross."""
    xs = t.get('xfader')
    if not xs:
        raise BandEqError(f"{t.get('a')}->{t.get('b')}: no crossfader curve to anchor the knobs on")
    b = np.array([q[0] for q in xs], float); x = np.array([q[1] for q in xs], float)
    k = np.where((x[:-1] < 0.5) & (x[1:] >= 0.5))[0]
    if x[0] >= 0.5:
        return 0.0
    if not k.size:
        raise BandEqError(f"{t.get('a')}->{t.get('b')}: crossfader never crosses 0.5")
    j = k[0]; c = b[j] + (0.5 - x[j]) / (x[j + 1] - x[j]) * (b[j + 1] - b[j])
    return float(c - t['start_bar'])


def _swap_span(out_low, in_low):
    """bars where either low lane is moving (what guardrails/tests read as trans['bass_swap'])."""
    mv = [p[0] for pts in (out_low, in_low) for p, q in zip(pts, pts[1:]) if abs(q[1] - p[1]) > 1e-4]
    return None if not mv else [round(min(mv), 3), round(max(mv) + STEP, 3)]


def apply_engine(decks, trans, sections_get, pinned=(), env=None, lows_of=None):
    """Replace every deck's fader (gain) and low/mid/high lanes with learned per-pair curves. Pinned outgoing tracks keep their lanes
    for that blend (logged). lows_of(track_id) must return the incoming source's per-bar low-band dB (no fallback).
    Returns the run record (per-blend choice + template usage vs pro rates)."""
    e = env or os.environ
    bad = [f for f in CONFLICT_FLAGS if _on(e.get(f))]
    if bad:
        raise BandEqError(f'BAND_EQ cannot run with {bad}: two lane writers')
    if lows_of is None:
        raise BandEqError('BAND_EQ needs lows_of (per-bar incoming source lows); no silent fallback')
    P = pack(); usage = {}; plan = {}
    picks = json.loads(e.get('BAND_EQ_PICK') or '{}')
    for i, t in enumerate(trans):
        A, Bd = decks[i], decks[i + 1]; s, e_ = float(t['start_bar']), float(t['end_bar']); X = e_ - s
        if t['a'] in pinned:
            t['band_eq'] = dict(skipped='pinned outgoing (plan pin keeps its fader/bass swap)'); continue
        key = f"{t['a']}>{t['b']}"
        if key in picks:  # joint picker's own choice for this window (parity: the ML path picks, this renders it)
            jp = picks.pop(key)
            if jp.get('version') != pack_version(P, e) or set(jp['params']) != set(P['params']):
                raise BandEqError(f'{key}: joint BAND_EQ record from pack {jp.get("version")} != {pack_version(P, e)}')
            usage[jp['template']] = usage.get(jp['template'], 0) + 1
            c = dict(template=jp['template'], score=jp['score'], usage_price=0.0, ranked=[], params=jp['params'], src='joint')
        else:
            c = choose(sections_get(t['a']), sections_get(t['b']), _src_bar(A, s), _src_bar(Bd, s), X, usage, P); c['src'] = 'engine'
        try:
            lo = lows_of(t['b'])
        except BandEqError:
            raise
        except Exception as ex:
            raise BandEqError(f"{t['b']}: lows_of failed: {ex}") from ex
        ib = incoming_bass_in_blend(Bd, lo, s, X)
        L = build_lanes(c['params'], s, X, xcross(t), in_bass=ib, never_ride=never_ride_on(e), late_handoff=late_handoff_on(e)); plan[i] = L
        t['band_eq'] = dict(src=c['src'], template=c['template'], score=c['score'], usage_price=c['usage_price'], ranked=c['ranked'][:3],
                            params={k: round(v, 3) for k, v in c['params'].items()},
                            in_bass=dict(kind=ib['kind'], at=None if ib['at'] is None else round(float(ib['at']), 3),
                                         src_bar=None if ib['src_bar'] is None else round(float(ib['src_bar']), 3),
                                         cut_anchor=L['cut_anchor'],
                                         late_handoff_delta=(L.get('fader') or {}).get('out', {}).get('late_handoff_delta')))
        t['bass_swap'] = L.get('bass_cut') or _swap_span(L['out']['low'], L['inn']['low']); t['high_bar'] = None; t['swap_phrase'] = False
        t['band_eq']['fader'] = L['fader']
        # the rendered faders ARE the crossfade now: log the virtual crossfader x = atan2(gB, gA) so every check that reads
        # t['xfader'] sees where the learned faders actually cross; the planned one is kept for the record
        ga = np.array([q[1] for q in L['out']['gain']]); gb = np.array([q[1] for q in L['inn']['gain']])
        xv = np.maximum.accumulate(np.arctan2(gb, ga) * 2 / np.pi); xv[0] = 0.0; xv[-1] = 1.0
        t['xfader_planned'] = t['xfader']; t['xfader'] = [[q[0], round(float(x), 5)] for q, x in zip(L['out']['gain'], xv)]
        t['tech'] = t['tech'] + (" + learned channel faders and 3-band EQ (length-aware pro curves)" if c['template'] is None
                                 else f" + learned channel faders and 3-band EQ (template {c['template']})")
    for i, d in enumerate(decks):
        old = d.get('auto') or {}
        for lane in ('gain', 'low', 'mid', 'high'):
            pts = []
            for j, side in ((i - 1, 'inn'), (i, 'out')):
                if not 0 <= j < len(trans):
                    continue
                if j in plan:
                    pts += plan[j][side][lane]
                else:  # pinned blend: keep its own old points inside that blend only
                    s, e_ = trans[j]['start_bar'], trans[j]['end_bar']
                    pts += [p for p in (old.get(lane) or []) if s - 1e-6 <= p[0] <= e_ + 1e-6]
            pts = sorted({round(p[0], 4): p for p in pts}.values(), key=lambda p: p[0])
            if pts:
                d['auto'][lane] = pts
            else:
                d['auto'].pop(lane, None)
    if picks:  # a joint record for a blend this run does not have: wrong ids or a stale env, never ignore it
        raise BandEqError(f'BAND_EQ_PICK has records for blends not in this run: {sorted(picks)}')
    sup = [f'{f}={e.get(f)}' for f in SUPERSEDES if _on(e.get(f))]
    lh = late_handoff_summary(plan, late_handoff_on(e))
    warn_late_handoff(lh)
    if P.get('kind') in ('length', 'pyfunc'):   # pyfunc: DJ-49 hill-climb port (no templates)
        return dict(version=pack_version(P, e), superseded=sup, highs_ovl=highs_ovl_on(e), n_blends=len(trans), n_learned=len(plan), late_handoff=lh)
    rate = P['rates']; n = max(1, sum(usage.values()))
    return dict(version=P['version'], superseded=sup, usage={str(k): usage.get(k, 0) for k in range(P['K'])},
                share_vs_pro={str(k): [round(usage.get(k, 0) / n, 3), rate[k]] for k in range(P['K'])},
                n_blends=len(trans), n_learned=len(plan), late_handoff=lh)


# ======================= v3: window-stable handoff timing (2026-11-28 chunk 4) =======================
# v1/v2 timed moves as a fraction of an auto-detected blend window; a 60 s vs 24 s clip moved that window 13..72 bars and
# the 'first overtake' swap jumped to 0 (wide_window.json). v3 times everything in bars from the pro's own fader cross,
# uses a change point on raw deck gains (v3c), and reports None (censored) instead of 0 when the clip never shows the outgoing on top.
DOM_SUST = 2       # a side must hold the top this many bars for a handoff to count (else censored)


def _changepoint(a, b, clip_db=10.0, quiet=-30.0):
    """bar k that best splits 'a on top' (before) from 'b on top' (after): argmax_k sum_{i>=k} d_i - sum_{i<k} d_i,
    d = clip(b - a, +-clip_db), bars where both decks are quiet ignored. Robust to short pops/dips (a late outgoing hit or a
    breakdown dip moves the score by a few bars' worth, not to the end). None = no handoff in this clip (censored)."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    d = np.clip(b - a, -clip_db, clip_db); d[(a < quiet) & (b < quiet)] = 0.0
    n = len(d)
    if n < 4:
        return None
    S = np.array([d[k:].sum() - d[:k].sum() for k in range(n + 1)])
    k = int(np.argmax(S))
    if k < DOM_SUST or k > n - DOM_SUST or d[:k].mean() >= 0 or d[k:].mean() <= 0:
        return None
    return k


def handoffs(dl):  # v3c: change point on RAW deck gains (both decks' NNLS gains sit in the same mix, so they compare directly;
    # a per-deck 'loudest quarter' reference lifted an already-fading outgoing by ~15 dB and moved Wxd's swap 6 bars late)
    if not dl or not all(k in dl for k in ('all',) + BANDS):
        return None
    n = int(dl.get('n_bars') or len(dl['all']['a']))
    def ref(x):
        return _med3(np.clip(np.asarray(x[:n], float), -60, 20))
    out = {key: _changepoint(ref(dl[band]['a']), ref(dl[band]['b']))
           for key, band in (('fader_cross', 'all'), ('bass_swap', 'bass'), ('mids_swap', 'mids'), ('highs_swap', 'highs'))}
    out['n_bars'] = n
    return out


# ---- v3 quality gate: only learn from blends whose handoff is clearly observed and whose deck separation looks physical ----
GHOST_DROP, GHOST_BACK, CONTRAST_DB, JITTER_DB = 15.0, 6.0, 3.0, 3.0


def _reentry(x, ref):
    """True if x falls GHOST_DROP below ref and later comes back within GHOST_BACK of ref for >= 2 bars (a deck that
    leaves and returns: on the corpus this was the NNLS separation leaking, e.g. st_09's incoming 'playing' 40 bars early)."""
    below = np.where(x < ref - GHOST_DROP)[0]
    if not below.size:
        return False
    back = x[below[0]:] >= ref - GHOST_BACK
    return any(e - s >= 2 for s, e in _runs(back))


def _runs(mask):
    m = np.asarray(mask, bool); out = []; i = 0
    while i < len(m):
        if m[i]:
            j = i
            while j < len(m) and m[j]:
                j += 1
            out.append((i, j)); i = j
        else:
            i += 1
    return out


def quality(dl):
    """{'ok', 'observed', 'reasons', **handoffs}. observed = fader cross and bass swap both found with >= CONTRAST_DB
    either side; ok = observed and the separation passes the ghost / jitter checks."""
    h = handoffs(dl)
    if h is None:
        return dict(ok=False, observed=False, reasons=['no deck_levels'])
    n = h['n_bars']; R = []
    ra = lambda band, s: _med3(np.clip(np.asarray(dl[band][s][:n], float), -60, 20))
    A, Bv = ra('all', 'a'), ra('all', 'b')
    if h['fader_cross'] is None:
        R.append('fader cross not observed')
    if h['bass_swap'] is None:
        R.append('bass swap not observed')
    else:
        d = np.clip(ra('bass', 'b') - ra('bass', 'a'), -10, 10); k = h['bass_swap']
        if not (d[:k].mean() <= -CONTRAST_DB and d[k:].mean() >= CONTRAST_DB):
            R.append(f'bass handoff contrast < {CONTRAST_DB} dB')
    observed = not R
    fc = h['fader_cross']
    if fc is not None:  # the outgoing's own breakdown (drop then return BEFORE the handoff) is music, not leakage; coming
        # back on top of the incoming after the fader cross is the late-pop artifact (Wxd bar 35, john_b_31 wide)
        back = (A[fc + 2:] > Bv[fc + 2:] + 1.0) & (A[fc + 2:] >= float(np.median(A[:3])) - GHOST_BACK)
        if any(e - s_ >= 2 for s_, e in _runs(back)):
            R.append('outgoing back on top after the fader cross')
    if _reentry(Bv[::-1], float(np.median(Bv[-3:]))):
        R.append('incoming ghost (at full, gone, then back)')
    jit = max(float(np.median(np.abs(np.diff(A[:6])))), float(np.median(np.abs(np.diff(Bv[-6:])))))
    if jit > JITTER_DB:
        R.append(f'solo jitter {jit:.1f} dB')
    return dict(ok=not R, observed=observed, reasons=R, **h)

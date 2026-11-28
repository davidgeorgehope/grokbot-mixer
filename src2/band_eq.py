"""BAND_EQ (2026-11-28, off by default; rollback BAND_EQ_OFF=1 or unset).

A DJ mixer has four independent automations per deck: the channel fader plus
three EQ knobs (low <150 Hz, mid 150-2000 Hz, high >2000 Hz — the same split
as engine.py). This module measures those curves on pro transitions and, when
the flag is on, both the default engine and the joint picker choose per-blend
EQ curves learned from that distribution. Hard checks still only veto.

Do not turn the flag on until the pro-blend + fresh-pair eval wins.
Pro tables: protrans/replica/band_eq/band_eq_pro.json (written by measure_corpus).
"""
from __future__ import annotations
import json, os, math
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
    e = env or os.environ
    return _on(e.get('BAND_EQ')) and not _on(e.get('BAND_EQ_OFF'))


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


def measure_knobs(dl):
    """Per-band, per-deck knob moves + the bass overlap mode, in the blend window measure_levels uses."""
    base = measure_levels(dl)
    kc = None if base is None else knob_curves(dl, base['blend_start'], base['blend_end'])
    if base is None or kc is None:
        return None
    fa, fb, K = kc
    s, e = base['blend_start'], base['blend_end']
    out = dict(blend_start=s, blend_end=e, blend_bars=base['blend_bars'], truncated=base['truncated'],
               bass_mode=base['bass_mode'], bass_both_full_frac=round(base['bass_both_full_bars'] / max(1, base['blend_bars']), 3),
               bass_swap_frac=base['bass_swap_frac'])
    for b in BANDS:
        ka, kb = K[b]
        out[b] = dict(out=_knob_move(ka, fa > ALIVE_DB, s, e, True), inn=_knob_move(kb, fb > ALIVE_DB, s, e, False))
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
        for _f in ('start_db', 'end_db', 'centre_frac', 'width_frac'):
            PARAMS.append((_b, _s, _f))
PARAMS.append(('bass', 'pair', 'swap_frac'))
PARAMS.append(('bass', 'pair', 'both_full_frac'))


def param_vec(k):
    """Fixed-length vector; a knob that does not move gets centre 0.5 / width 0 (its start==end level carries it)."""
    v = []
    for b, s, f in PARAMS:
        if s == 'pair':
            x = k.get('bass_swap_frac') if f == 'swap_frac' else k.get('bass_both_full_frac')
            v.append(np.nan if x is None else float(x)); continue
        m = (k.get(b) or {}).get(s)
        if not m:
            v.append(np.nan); continue
        if f in ('start_db', 'end_db'):
            v.append(float(m[f]))
        elif not m['moved']:
            v.append(0.5 if f == 'centre_frac' else 0.0)
        else:
            v.append(float(m[f]))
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
        if k is None or k['truncated'] or ob is None or ib is None:
            continue
        sa = (feat.get('track_a') or {}).get('sections') or {}; sb = (feat.get('track_b') or {}).get('sections') or {}
        off = k['blend_start'] - PRE_BARS
        out.append(dict(id=rec['id'], dj=rec.get('dj'), mix_id=rec.get('mix_id'),
                        x=pair_feats(sa, sb, ob + off, ib + off, k['blend_bars']), k=k))
    return out


# ======================= live: choose per-pair knob curves, build lanes =======================
class BandEqError(RuntimeError):
    """Raised (never swallowed) when BAND_EQ is on and a curve cannot be produced."""


PACK_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'protrans', 'replica', 'band_eq', 'pack')
_PK = {}


def pack(dest=None):
    dest = dest or os.environ.get('BAND_EQ_PACK') or PACK_DIR
    if dest not in _PK:
        pj = os.path.join(dest, 'pack.json')
        if not os.path.exists(pj):
            raise BandEqError(f'BAND_EQ on but no pack at {pj} (run protrans/replica/band_eq/fit.py)')
        import lightgbm as lgb
        P = json.load(open(pj))
        P['_clf'] = lgb.Booster(model_file=os.path.join(dest, 'template_clf.txt'))
        P['_ref'] = {j: lgb.Booster(model_file=os.path.join(dest, f'ref_{j}.txt')) for j, r in enumerate(P['refine']) if r}
        _PK[dest] = P
    return _PK[dest]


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


def _knob_db(t, s_db, e_db, c, w):
    """raised-cosine knob move from s_db to e_db centred at c (bars) over w bars."""
    u = np.clip((t - (c - w / 2)) / max(w, 1e-6), 0, 1)
    return s_db + (e_db - s_db) * (1 - np.cos(np.pi * u)) / 2


LANE = {'bass': 'low', 'mids': 'mid', 'highs': 'high'}
MIN_W = 1.0          # bars: a knob turn shorter than one bar steps > 0.25 per 1/16 bar (X1 smoothness)
STEP = 0.25          # lane points every quarter bar


def build_lanes(params, s, X):
    """{'out': {lane: pts}, 'in': {lane: pts}} for one blend starting at mix bar s, X bars long.
    Knobs are gains relative to the deck's fader (the crossfader stays separate), -40 dB (kill) .. +BOOST_DB. Lanes start (outgoing) and end (incoming)
    at unity so the deck is untouched outside its blends; the bass keeps an overlap around the learned swap (no bass hole)."""
    if X < 4:
        raise BandEqError(f'blend of {X} bars is too short for knob curves')
    p = params; t = np.arange(0, X + 1e-9, STEP)
    sw = p['bass.pair.swap_frac'] * X
    out, inn = {}, {}
    for b in BANDS:
        g = lambda f: p[f'{b}.{f}']
        oc, ow = g('out.centre_frac') * X, max(MIN_W, g('out.width_frac') * X)
        ic, iw = g('inn.centre_frac') * X, max(MIN_W, g('inn.width_frac') * X)
        if b == 'bass':  # incoming lows fully open by the learned swap; outgoing lows stay full for the learned overlap, then turn
            ov = p['bass.pair.both_full_frac'] * X
            ic = min(ic, sw - iw / 2)
            oc = min(max(oc, sw + ov + ow / 2), X - ow / 2)
        o = _knob_db(t, 0.0, g('out.start_db'), MIN_W / 2, MIN_W) + _knob_db(t, 0.0, g('out.end_db') - g('out.start_db'), oc, ow)
        i = _knob_db(t, g('inn.start_db'), g('inn.end_db'), ic, iw)
        i = i + _knob_db(t, 0.0, -g('inn.end_db'), X - MIN_W / 2, MIN_W)  # back to unity by the blend end
        o, i = np.fmin(o, BOOST_DB), np.fmin(i, BOOST_DB)
        lin = lambda d: np.where(d <= KNOB_FLOOR + 0.1, 0.0, 10 ** (d / 20))
        out[LANE[b]] = [[round(float(s + a), 4), round(float(v), 5)] for a, v in zip(t, lin(o))]
        inn[LANE[b]] = [[round(float(s + a), 4), round(float(v), 5)] for a, v in zip(t, lin(i))]
    for side in (out, inn):
        for k, pts in side.items():
            if not all(np.isfinite(v) for _, v in pts):
                raise BandEqError(f'non-finite {k} lane')
    return dict(out=out, inn=inn)


# ======================= default engine hook (src2/mix_simple.py) =======================
CONFLICT_FLAGS = ('BASS_WAIT', 'PRO_FADE', 'BASS_FILL', 'MID_HOLD', 'GRAPH_CUT')  # other lane writers: never mix two EQ systems silently


def _src_bar(deck, mix_bar):
    k = int(round(mix_bar - deck['start_bar']))
    if not 0 <= k < len(deck['full_map']):
        raise BandEqError(f"{deck['id']}: mix bar {mix_bar} outside its map")
    v = deck['full_map'][k]
    return float(v[0] if isinstance(v, (list, tuple)) else v)


def _swap_span(out_low, in_low):
    """bars where either low lane is moving (what guardrails/tests read as trans['bass_swap'])."""
    mv = [p[0] for pts in (out_low, in_low) for p, q in zip(pts, pts[1:]) if abs(q[1] - p[1]) > 1e-4]
    return None if not mv else [round(min(mv), 3), round(max(mv) + STEP, 3)]


def apply_engine(decks, trans, sections_get, pinned=(), env=None):
    """Replace every deck's low/mid/high lanes with learned per-pair knob curves. Pinned outgoing tracks keep their lanes
    for that blend (logged). Returns the run record (per-blend choice + template usage vs pro rates)."""
    e = env or os.environ
    bad = [f for f in CONFLICT_FLAGS if _on(e.get(f))] + (['FADE=graphcut'] if e.get('FADE') == 'graphcut' else [])
    if bad:
        raise BandEqError(f'BAND_EQ cannot run with {bad}: two lane writers')
    P = pack(); usage = {}; plan = {}
    for i, t in enumerate(trans):
        A, Bd = decks[i], decks[i + 1]; s, e_ = float(t['start_bar']), float(t['end_bar']); X = e_ - s
        if t['a'] in pinned:
            t['band_eq'] = dict(skipped='pinned outgoing (plan pin keeps its fader/bass swap)'); continue
        c = choose(sections_get(t['a']), sections_get(t['b']), _src_bar(A, s), _src_bar(Bd, s), X, usage, P)
        L = build_lanes(c['params'], s, X); plan[i] = L
        t['band_eq'] = dict(template=c['template'], score=c['score'], usage_price=c['usage_price'], ranked=c['ranked'][:3],
                            params={k: round(v, 3) for k, v in c['params'].items()})
        t['bass_swap'] = _swap_span(L['out']['low'], L['inn']['low']); t['high_bar'] = None; t['swap_phrase'] = False
        t['tech'] = t['tech'] + f" + learned 3-band EQ (template {c['template']})"
    for i, d in enumerate(decks):
        old = d.get('auto') or {}
        for lane in ('low', 'mid', 'high'):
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
    rate = P['rates']; n = max(1, sum(usage.values()))
    return dict(version=P['version'], usage={str(k): usage.get(k, 0) for k in range(P['K'])},
                share_vs_pro={str(k): [round(usage.get(k, 0) / n, 3), rate[k]] for k in range(P['K'])},
                n_blends=len(trans), n_learned=len(plan))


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

#!/usr/bin/env python3
"""Mix 12 planner veto (2026-12-01, the listener ear fault on Mix 11 blend 6):

Daydreaming -> Haven: Haven cued at drop 32 so the official in_bass detector
(kind=first, src 46) landed at relative bar 14 of a 16-bar fade, the same
moment the outgoing channel fader dumped and the xfader jumped 0.50->1.
QA/halfbeat had passed. Also a ~7-8 dB bass hole near the blend.

Veto (do not loosen beat thresholds, do not disable BAND_EQ):
  1. in_bass kind=first in the last LATE_BARS of the window (outgoing fader is
     still held under pack_v4 when the cut is re-anchored that late).
  2. Opening lows hole: outgoing lows already HOLE_DB under the track body in
     the first OPEN_BARS, and the incoming bass is not already present.

Writes a SEESAW_BANFILE-shaped dict { 'a>b': [out_win, ...] }.
usage: python3 mix12/veto_windows.py [pair_table.json] [out.json]
"""
import json, os, sys
import numpy as np
sys.path.insert(0, '/workspace/mixes/src2')
import band_eq as BEQ

LATE_BARS = 2.0
# 2026-12-04 (Mix 13, issue filed): HOLE_DB=7 fired on ~26% of real pro blends (pro_pass SUSPECT >5%): pros routinely start a blend
# over an outro/breakdown whose bass is gone. Recalibrated to the pro p95 from protrans/calib_open_lows_hole.py (the only allowed recalibration).
# Rollback: VETO_HOLE_DB_LEGACY=1 (old 7 dB). The late_in_bass veto (pro fire rate ~3%) is unchanged.
_CAL = '/workspace/mixes/protrans/results/veto_open_lows_calib.json'
HOLE_DB = 7.0 if os.environ.get('VETO_HOLE_DB_LEGACY') == '1' else float(json.load(open(_CAL))['hole_db_p95'])
OPEN_BARS = 2
SEESAW10 = '/workspace/mixes/src2/seesaw_ban_10.json'


def _lo(tid):
    p = f'/workspace/mixes/src2/st/{tid}.json'
    return np.asarray(json.load(open(p))['bar']['low'], float)


def _body(lo):
    fin = lo[np.isfinite(lo) & (lo > -80)]
    return float(np.percentile(fin, 80)) if fin.size else None


def _out_start(kind, e, X):
    """First outgoing source bar under the blend (same idea as plan_search windows for kind n / loops)."""
    if kind in ('la', 'ab', 'lx'):
        return None  # looped phrase: opening hole is the phrase, not a tail drop-off
    return int(e - X)


def _incoming_full_map(kind, ib, X, past=None):
    """Incoming source bars along the mix, matching plan_search windows() plus continuation after the blend.
    lb/ab loop the 16-bar phrase ib..ib+16 through the fade, then continue from ib+16. Linear n maps ib, ib+1, ...
    Used so late_in_bass is measured in mix-relative bars (same as band_eq.incoming_bass_in_blend), not source-ib."""
    past = BEQ.IN_BASS_PAST if past is None else past
    n = int(X + past) + 1
    if kind in ('lb', 'ab'):
        return [[(ib + (k % 16)) if k < X else (ib + 16 + (k - X)), 'mix'] for k in range(n)]
    return [[int(ib) + k, 'mix'] for k in range(n)]


def classify(a, b, w):
    kind, e, p, ib, X = w
    reasons = []
    lo_b = _lo(b)
    # Walk the actual incoming map (loops included). source_bass_entry(ib, ib+X) is linear source-space
    # and missed Mix 12 #16: lb ['lb',128,None,32,32] loops phrase 32-48 for the whole fade, so first bass
    # at src 48 is mix-relative at=32 (end of a 32-bar fade — the Haven pattern), not at=16.
    deck = dict(id=b, start_bar=0, full_map=_incoming_full_map(kind, ib, X))
    info = BEQ.incoming_bass_in_blend(deck, lo_b, 0, X)
    ikind, at, entry = info['kind'], info['at'], info['src_bar']
    if ikind == 'first' and at is not None and at >= (X - LATE_BARS):
        reasons.append(f'late_in_bass:first@{at:.1f}/{X}')
    start = _out_start(kind, e, X)
    if start is not None:
        lo_a = _lo(a)
        body = _body(lo_a)
        if body is not None and start >= 0:
            sl = [lo_a[i] for i in range(start, min(len(lo_a), start + OPEN_BARS)) if np.isfinite(lo_a[i])]
            if sl:
                hole = body - float(np.median(sl))
                if hole >= HOLE_DB and ikind != 'already':
                    reasons.append(f'open_lows_hole:{hole:.1f}dB')
    return reasons, dict(in_bass=ikind, at=None if at is None else round(at, 2), src_bar=entry)


def main():
    table_path = sys.argv[1] if len(sys.argv) > 1 else os.environ.get('PAIR_TABLE', 'pair_table_12.json')
    if not os.path.isabs(table_path):
        table_path = os.path.join('/workspace/mixes/src2', table_path)
    out_path = sys.argv[2] if len(sys.argv) > 2 else '/workspace/mixes/mix12/window_ban.json'
    T = json.load(open(table_path))
    bans = {}
    if os.path.exists(SEESAW10):
        bans = json.load(open(SEESAW10))
        if not isinstance(bans, dict):
            bans = {}
    n_late = n_hole = n_wins = n_pairs = 0
    examples = []
    for k, row in T['pairs'].items():
        if not row.get('key_ok'):
            continue
        a, b = k.split('>', 1)
        n_pairs += 1
        for win in row.get('wins') or []:
            w = win['w']
            n_wins += 1
            reasons, _meta = classify(a, b, w)
            if not reasons:
                continue
            if any(r.startswith('late_in_bass') for r in reasons):
                n_late += 1
            if any(r.startswith('open_lows_hole') for r in reasons):
                n_hole += 1
            lst = bans.setdefault(k, [])
            if w not in lst:
                lst.append(w)
            if len(examples) < 12:
                examples.append(dict(pair=k, w=w, reasons=reasons, **_meta))
    # stable lists
    for k in list(bans):
        # already lists
        pass
    json.dump(bans, open(out_path, 'w'))
    # self-check the known Mix 11 fault (tracks may not be in this crate)
    known = ['n', 128, None, 32, 16]
    try:
        r, m = classify('MoYkYkoeb84', '5196v8VY1LI', known)
    except Exception as e:
        r, m = [f'error:{e}'], {}
    print(json.dumps(dict(
        out=out_path, pairs_scanned=n_pairs, wins_scanned=n_wins,
        late_in_bass=n_late, open_lows_hole=n_hole,
        banned_pairs=sum(1 for k, vs in bans.items() if vs),
        banned_windows=sum(len(vs) for vs in bans.values()),
        known_fault_Daydreaming_Haven=dict(w=known, reasons=r, **m),
        examples=examples,
    ), indent=2))


if __name__ == '__main__':
    main()


def veto_plan(plan):
    """Every blend of a plan through classify(). Returns [(i, a, b, out_win, reasons, info)] for blends
    with any veto reason (late_in_bass or open_lows_hole). Mix 12 r1c lesson: the #1 repair accepted
    lb,112,None,32,16 (late_in_bass first@22/16) because only #16 was re-vetted."""
    bad = []
    for i in range(len(plan) - 1):
        a, b, w = plan[i]['id'], plan[i + 1]['id'], plan[i].get('out_win')
        if not w:
            continue
        r, info = classify(a, b, tuple(w))
        if r:
            bad.append((i, a, b, list(w), r, info))
    return bad

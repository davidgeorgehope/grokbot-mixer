"""BASS_ENTRY_SHIFT (research prototype 2026-12-02, OFF by default; issue #53 Daydreaming->Haven).

Switch-point alignment for the window choice, in both engines. Zehren, Alunno & Bientinesi (CMJ 2022) define the
"switch point" as the moment the incoming track becomes musically prevalent and place it before / at the incoming
track's first point of salience; SetFlow (Evans, 2026) gives the DnB bass-swap rule "keep the old bass on and swap on
the drop". Our live engines pick windows without looking at WHERE the incoming bass enters, and the live in-bass-timed
BAND_EQ cut then has to follow it. When the incoming bass first reaches body in the last bars of the fade (or just after
it) the outgoing is held full to the end and dumped on the same beat the new bass lands: the listener's Mix 11 17:58 "train
wreck" (#53).

Pro prior (protrans/research_1202/inbass_position.py, 185 st-backed corpus_v2 pro blends, the live
band_eq.source_bass_entry detector): the incoming bass first lands at >= 0.875 of the window (or after it) in 11% of pro
blends (24/185 = 13% incl. 'just after the window'); our live default picks do it in 26% (dev27) / 39% (fresh18),
Fisher p = 0.006 pooled (ML picks: 18%, p = 0.47). The late bin's own pro MASS (13%) is not small, its RATE in our picks is: so the trigger is the
over-represented 'late' bin, and the destination is the non-late bin with the largest pro share. The prior is the pro share per position bin
(already / first in [0,.25) [.25,.5) [.5,.75) [.75,.875) / late >= .875 / never), stored in bass_entry_prior.json.

Rule of the prototype: only a window in the 'late' bin is touched. Keep the exit and the length; try incoming cues on
the 8-bar phrase grid (ib +-8, +-16). A candidate must be a legal natural window (ridegate_live._legal_natural), must not
start strictly inside an incoming drop (same rule as LINGER_SHIFT), must not be 'late' itself, must pass the linger guard when that is on, and must pass the lock + pump previews. The highest pro
share wins (ties: smallest move). If nothing qualifies the window is kept and the reason is logged (no fallback to
another path; the decision is in dec['bass_entry_shift']).

Wiring: install() wraps ridegate_live.maybe_apply, which both the default (ridegate) and the ML (JOINT_PICKER) paths
go through, so both engines get it. Not wired into ridegate_live.py itself tonight because the Mix 12 overnight job
imports that module. Rollback: unset BASS_ENTRY_SHIFT (or do not call install()).
"""
from __future__ import annotations
import json, os
import numpy as np

H = os.path.dirname(os.path.abspath(__file__))
FLAG = 'BASS_ENTRY_SHIFT'
PRIOR = os.path.join(H, 'bass_entry_prior.json')
BINS = ('already', 'f0', 'f1', 'f2', 'f3', 'late', 'never')
LATE_FRAC = 0.875
SHIFTS = (8, -8, 16, -16)


def _on(v):
    return str(v or '').strip().lower() not in ('', '0', 'false', 'none', 'no')


def flag_on(env=None):
    env = env or {}
    if _on(env.get(FLAG + '_OFF') or os.environ.get(FLAG + '_OFF')):
        return False
    return _on(env.get(FLAG) or os.environ.get(FLAG))


def bin_of(kind, at, X):
    if kind == 'already':
        return 'already'
    if kind == 'never' or at is None:
        return 'never'
    f = float(at) / float(X)
    if f >= LATE_FRAC:
        return 'late'
    return ('f0', 'f1', 'f2', 'f3')[min(3, int(f / 0.25)) if f < 0.75 else 3]


def build_prior(pro_rows, dest=PRIOR):
    c = {b: 0 for b in BINS}
    for r in pro_rows:
        c[bin_of(r['kind'], r.get('at'), r['X'])] += 1
    n = sum(c.values())
    share = {b: (c[b] + 1) / (n + len(BINS)) for b in BINS}   # Laplace
    out = dict(note='pro share of incoming-bass entry position bins (BASS_ENTRY_SHIFT prior)', n=n, counts=c, share=share,
               late_frac=LATE_FRAC, source='protrans/research_1202/inbass_position_1202.json pro_rows')
    json.dump(out, open(dest, 'w'), indent=1)
    return out


_PRI = None
def prior():
    global _PRI
    if _PRI is None:
        if not os.path.exists(PRIOR):
            raise FileNotFoundError(f'BASS_ENTRY_SHIFT prior missing: {PRIOR}')
        _PRI = json.load(open(PRIOR))
    return _PRI


def _lows(yt):
    import paths
    for root in (paths.SRC2, os.path.join(paths.MIXES, 'src2'), os.path.join(paths.MIXES, 'src2_pin_n1121')):
        p = os.path.join(root, 'st', f'{yt}.json')
        if os.path.exists(p):
            lo = json.load(open(p))['bar'].get('low')
            if lo is not None:
                return np.asarray(lo, float)
    raise FileNotFoundError(f'BASS_ENTRY_SHIFT: no st/{yt}.json with per-bar lows')


def entry(b_yt, win, lo=None):
    """(kind, at) of the incoming bass for a natural window, same detector as the live BAND_EQ cut (linear 'n' map)."""
    import band_eq as B
    lo = _lows(b_yt) if lo is None else lo
    ib, X = int(win[3]), int(win[4])
    bar, kind = B.source_bass_entry(lo, ib, ib + X)
    return kind, (None if bar is None else float(bar) - ib)


def shift(sa, sb, win, a_yt, b_yt, env=None):
    """Returns (new_win, info). new_win == win when not applied."""
    import ridegate_live as R
    info = dict(applied=False, from_win=list(win) if win else None)
    if not win or win[0] != 'n' or len(win) < 5:
        info['reason'] = 'not_natural'; return win, info
    lo = _lows(b_yt); X = int(win[4]); e = int(win[1]); ib = int(win[3])
    k0, a0 = entry(b_yt, win, lo); b0 = bin_of(k0, a0, X)
    sh = prior()['share']
    info.update(kind=k0, at=a0, bin=b0)
    if b0 != 'late':
        info['reason'] = 'not_late'; return win, info
    cands = []
    for d in SHIFTS:
        ib2 = ib + d; w2 = ['n', e, None, ib2, X]
        if not R._legal_natural(sa, sb, w2):
            continue
        if R._starts_mid_drop(sb, ib2):
            continue
        k2, a2 = entry(b_yt, w2, lo); b2 = bin_of(k2, a2, X)
        if b2 == 'late':
            continue
        cands.append((-sh[b2], abs(d), d, w2, k2, a2, b2))
    info['n_cands'] = len(cands)
    if not cands:
        info['reason'] = 'no_legal_non_late'; return win, info
    cands.sort(key=lambda c: (c[0], c[1]))
    import ride_preview as RP
    blocked = []
    for c in cands:
        w2 = c[3]
        if R.linger_guard_on():
            lb = R.linger_bars(sa, sb, w2)
            if lb > R.linger_threshold():
                blocked.append((c[2], 'linger')); continue
        if RP.lock_preview_on():
            lk = RP.preview_lock(a_yt, b_yt, w2)
            if not lk.get('ok', True):
                blocked.append((c[2], 'lock')); continue
        if RP.pump_preview_on():
            pp = RP.pump_preview(sa, sb, a_yt, b_yt, w2)
            if not pp.get('ok', True):
                blocked.append((c[2], 'pump')); continue
        info.update(applied=True, reason='shifted', win=list(w2), shift_bars=c[2], new_kind=c[4], new_at=c[5], new_bin=c[6],
                    blocked=blocked)
        return list(w2), info
    info.update(reason='previews_blocked', blocked=blocked)
    return win, info


_ORIG = None
def install():
    """Wrap ridegate_live.maybe_apply (shared by the default ridegate path and JOINT_PICKER). Idempotent."""
    global _ORIG
    import ridegate_live as R
    if _ORIG is not None:
        return
    _ORIG = R.maybe_apply

    def maybe_apply(pack, sa, sb, default_win, cs, a_yt=None, b_yt=None, pid='live', env=None, **kw):
        hit, dec, injected = _ORIG(pack, sa, sb, default_win, cs, a_yt=a_yt, b_yt=b_yt, pid=pid, env=env, **kw)
        if not flag_on(env):
            return hit, dec, injected
        dec = dec if dec is not None else {}
        if dec.get('linger_blocked'):
            dec['bass_entry_shift'] = dict(applied=False, reason='linger_blocked_upstream'); return hit, dec, injected
        cur = list(hit['win']) if hit is not None else list(default_win or [])
        sa_u, sb_u = sa, sb
        new, info = shift(sa_u, sb_u, cur, a_yt, b_yt, env)
        info['from'] = 'ride' if hit is not None else 'engine_default'
        dec['bass_entry_shift'] = info
        if not info.get('applied'):
            return hit, dec, injected
        dec['win'] = list(new); dec['cue'] = new[3]
        bmap = dec.get('band_eq_by_win') or {}
        info['beq_src'] = 'joint' if json.dumps([int(v) if isinstance(v, (int, float)) else v for v in new]) in bmap else 'engine_pack'
        h2 = next((c for c in cs if list(c.get('win') or []) == list(new)), None)
        inj = False
        if h2 is None:
            h2 = dict(fam='ridegate_live', win=list(new), env={}, cost=0.0, picker_injected=True, bass_entry_shifted=True)
            cs.append(h2); inj = True
        return h2, dec, inj or injected

    R.maybe_apply = maybe_apply

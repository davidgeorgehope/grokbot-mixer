"""RENDER CHECKS for the climb's score (lane-level replicas of the clip-gate checks that vetoed the Soft-DTW curve pack).
Every check is measured as a CONTINUOUS violation size (0 = passes the real check's threshold), on the 32 curve params -> lanes
(band_eq_frozen.build_lanes, crossfader cross at X/2, as overlay.lanes_db) over the pair's real source band power at the blend's exit/cue
(overlay features): the rendered-minus-dry gain of each deck is sum_b P_b g_b^2 / sum_b P_b, the same quantity the audio tests read."""
import numpy as np
import band_eq_frozen as BE
BAR_STEP = 1 / 16; BEQ_MAX = 10 ** (6 / 20); TAIL_SHY_DB = 1.73   # pro p95 of the incoming gain shortfall (protrans/results/tail_exit_shy_calib.json)
CHECKS = ('knob_smooth', 'bass_smooth', 'fader_step', 'tail_drop', 'knob_range', 'knob_unity', 'fader_mono')
UNIT = dict(knob_smooth=0.25, bass_smooth=0.25, fader_step=3.0, tail_drop=6.0, knob_range=0.25, knob_unity=0.1, fader_mono=0.1)   # one 'natural step' of each check (its own threshold scale)
CAP = 3.0   # a violation counts at most 3 units, like the curve-distance clip in grader.py


def _heads_to_phrase(x):   # guardrails.x1_check: a 1-bar phrase-exit dump may start up to 2.5 bars before an 8-bar line
    if x is None: return False
    r = x % 8; return r <= 0.26 or (8 - r) <= 2.5


def _phrase_exit(x):       # test_outgoing_audio_tail_never_drops_abruptly
    if x is None or x < 0: return False
    r = int(x) % 8; return r == 0 or r >= 6


def _pw(S, pos):
    i = np.round(pos).astype(int); ok = (i >= 0) & (i < len(S)); P = np.full((len(pos), 3), 1e-12)
    P[ok] = 10 ** (S[i[ok]] / 10); return P


def violations(params, X, ex, cue, SA, SB, xc=None):
    """params: 32 floats (no NaN); X blend bars; ex/cue: exit/cue bars in the tracks; SA/SB: [bars,3] source band dB. -> {check: size >= 0}. xc: crossfader cross in bars from the start (default X/2, the overlay's convention; the pro's measured cross for pro rows)."""
    X = float(X); p = {f'{b}.{s}.{f}': float(v) for (b, s, f), v in zip(BE.PARAMS, params)}
    L = BE.build_lanes(p, 0.0, X, X / 2.0 if xc is None else float(np.clip(xc, 0.5, X - 0.5))); bars = np.arange(0, X + 1e-9, BAR_STEP); out = {}
    lin = lambda pts: np.interp(bars, [q[0] for q in pts], [q[1] for q in pts])
    ks = rg = un = bs = 0.0
    for side in ('out', 'inn'):
        for lane in ('low', 'mid', 'high'):
            pts = L[side][lane]; lv = lin(pts)
            rg = max(rg, -lv.min(), lv.max() - BEQ_MAX); ks = max(ks, np.abs(np.diff(lv)).max() - 0.25)
            un = max(un, abs(lv[0] - 1) if side == 'out' else abs(lv[-1] - 1))
            if lane == 'low': bs = max(bs, np.abs(np.diff([q[1] for q in pts])).max() - 0.25)
    out.update(knob_range=max(rg, 0), knob_unity=max(un - 1e-3, 0), knob_smooth=max(ks, 0), bass_smooth=max(bs, 0))
    fs = mono = 0.0
    for side in ('out', 'inn'):
        gv = lin(L[side]['gain']); db = np.maximum(20 * np.log10(np.maximum(gv, 1e-6)), -24.0); dg = np.diff(gv)
        mono = max(mono, dg.max() if side == 'out' else (-dg).max())
        if side == 'out':
            for i in range(max(0, len(db) - 4)):
                d = db[i + 4] - db[i]
                if d < -3 - 1e-9 and not (_heads_to_phrase(bars[i]) or _heads_to_phrase(ex + bars[i])): fs = max(fs, -d - 3)
    out.update(fader_step=fs, fader_mono=max(mono - 1e-6, 0))
    tb = np.arange(-1, int(X)) + 0.5; n = len(tb)   # bar -1 is the pre-blend reference bar
    def deck_gain(side, S, pos0):
        P = _pw(S, pos0 + tb); g = np.stack([np.interp(tb.clip(0, X), [q[0] for q in L[side][ln]], [q[1] for q in L[side][ln]]) for ln in ('low', 'mid', 'high')], 1)
        fa = np.interp(tb.clip(0, X), [q[0] for q in L[side]['gain']], [q[1] for q in L[side]['gain']])[:, None]
        gg = np.where((tb < 0)[:, None], 1.0, fa * g)
        db = lambda z: 10 * np.log10(z + 1e-12)
        return db((P * gg ** 2).sum(1)), db((P * gg ** 2).sum(1)) - db(P.sum(1))
    Lv, G = deck_gain('out', SA, ex); _, Gb = deck_gain('inn', SB, cue); ref = Lv[0]; Lr = Lv - ref; tl = 0.0
    for k in range(2, n):
        d = G[k] - G[k - 1]
        if Lr[k - 1] > -20 and d < -6 and Lr[k] - Lr[k - 1] < -6:
            rel = k - 1; sb = ex + rel
            if (_phrase_exit(sb) or _phrase_exit(rel)) and Gb[k] >= Gb[-1] - TAIL_SHY_DB: continue
            tl = max(tl, -d - 6)
    out['tail_drop'] = tl
    return out


def pen(v):
    """per-check penalty units of one pair: violation size / its natural step, capped."""
    return {c: float(min(max(v[c], 0.0) / UNIT[c], CAP)) for c in CHECKS}


def clip_params(params, lo, hi):
    """what the engine does to every learned curve before building lanes (band_eq._choose_pyfunc: clip to the pro p5..p95)."""
    return np.clip(np.asarray(params, float), lo, hi)

"""Adaptive frequency-domain deck separation (issue #27).

Today's default is the original global-lag magnitude NNLS (`DECK_SEP=ls`).
`DECK_SEP=adaptive` turns on piecewise-lag STFT complex Wiener filtering
(reference cancellation), deck gating, and a per-bar fit residual.

Rollback: DECK_SEP=ls or DECK_SEP_OFF=1.
Do not change the default until the 24 s vs 60 s stability check wins.
"""
from __future__ import annotations

import os
import numpy as np

import diagnose_gap as D
import version_match

SR = D.SR
BAR_SEC = D.BAR_SEC
HOP_S = 0.25
LOCATE_PRE, LOCATE_POST = 24.0, 40.0
RESIDUAL_GATE = 0.85  # floor bars the two refs clearly did not explain (third track / miss)
REFINE_WIN_S = 8.0
REFINE_MAX_S = 0.25   # local kick-env search; a cap hit is treated as a miss
STFT_NPER = 2048
STFT_HOP = 512
LAG_WIN_S = 1.0
LAG_HOP_S = 0.5
LAG_SEARCH_S = 0.15
LAG_STEP_S = 0.02          # max lag change per lag-hop (~4% speed)
FORGET = 0.92
RIDGE = 1e-4
Z_ON, Z_FULL = 3.5, 7.0
NC_ON, NC_FULL = 0.12, 0.45   # waveform corr at the chosen lag (presence)
GATE_FORCE = 0.2           # presence below this is treated as off
GATE_HOLD_S = 2.5          # stay on this long after a brief presence dip
MODES = ('ls', 'adaptive', 'lag_nnls')


def _on(v):
    return str(v or '').strip().lower() not in ('', '0', 'false', 'none', 'no', 'off')


def mode(env=None):
    e = env or os.environ
    if _on(e.get('DECK_SEP_OFF')):
        return 'ls'
    m = str(e.get('DECK_SEP') or 'ls').strip().lower()
    if m in ('1', 'true', 'on', 'yes', 'adaptive', 'aec', 'wiener'):
        return 'adaptive'
    if m in ('lag_nnls', 'piecewise', 'lag'):
        return 'lag_nnls'
    return 'ls'


def place_array(src, track_t, mix_t, n_pro, rate=1.0, sr=SR):
    """Map a already-decoded source onto the mix clip timeline (no ffmpeg)."""
    src = np.asarray(src, float)
    src_t0 = float(track_t) - float(mix_t) * rate
    t_mix = np.arange(int(n_pro)) / float(sr)
    idx = (src_t0 + t_mix * rate) * sr
    return np.interp(idx, np.arange(len(src), dtype=float), src, left=0.0, right=0.0).astype(np.float32)


def apply_lag_track(y, lags, hop, sr=SR):
    """Variable delay: output[t] = y[t - lag(t)]. `lags` is samples at `hop` spacing."""
    y = np.asarray(y, float)
    lags = np.asarray(lags, float)
    if lags.size == 0:
        return y.astype(np.float32)
    t = np.arange(len(y), dtype=float)
    tt = (np.arange(len(lags)) + 0.5) * hop
    lag_t = np.interp(t, tt, lags, left=lags[0], right=lags[-1])
    return np.interp(t - lag_t, t, y, left=0.0, right=0.0).astype(np.float32)


def _bandpass(y, lo, hi, sr=SR):
    """Zero-phase FFT band-pass; used so lag estimates are not pulled around by DC/air."""
    y = np.asarray(y, float)
    if y.size < 16:
        return y
    Y = np.fft.rfft(y)
    f = np.fft.rfftfreq(len(y), 1.0 / sr)
    Y[(f < lo) | (f > hi)] = 0
    return np.fft.irfft(Y, len(y))


def gcc_phat_lag(mix, src, max_lag):
    """Lag in samples (positive = src delayed) and peak z-score.

    Mid-band regularized cross-correlation (plain xcorr plus a gentle PHAT
    floor). Pure PHAT was tried and locked onto a false lag-0 peak on
    band-limited audio, which is exactly the source-alignment failure
    issue #27 has to fix.
    """
    n = min(len(mix), len(src))
    if n < 16 or max_lag < 2:
        return 0.0, 0.0
    x = _bandpass(mix[:n], 120.0, 5000.0)
    y = _bandpass(src[:n], 120.0, 5000.0)
    x = x - x.mean()
    y = y - y.mean()
    if np.max(np.abs(x)) < 1e-9 or np.max(np.abs(y)) < 1e-9:
        return 0.0, 0.0
    nfft = 1 << int(np.ceil(np.log2(2 * n - 1)))
    # Plain mid-band xcorr. PHAT-style whitening (even regularized) put a
    # false peak at lag 0 on band-limited audio and refused to follow drift.
    R = np.fft.rfft(x, nfft) * np.conj(np.fft.rfft(y, nfft))
    cc = np.fft.irfft(R, nfft)
    cc = np.concatenate([cc[-max_lag:], cc[:max_lag + 1]])
    i = int(np.argmax(cc))
    # parabolic interpolation for a sub-sample lag
    if 0 < i < len(cc) - 1:
        a, b, c = float(cc[i - 1]), float(cc[i]), float(cc[i + 1])
        den = (a - 2 * b + c)
        frac = 0.5 * (a - c) / den if abs(den) > 1e-18 else 0.0
        frac = float(np.clip(frac, -0.6, 0.6))
    else:
        frac = 0.0
    peak = float(cc[i])
    med = float(np.median(cc))
    mad = float(np.median(np.abs(cc - med))) + 1e-12
    z = (peak - med) / mad
    return float(i - max_lag + frac), z


def lag_track(mix, src, win_s=LAG_WIN_S, hop_s=LAG_HOP_S, search_s=LAG_SEARCH_S):
    """Residual lag (samples) and presence in [0, 1] on a hop_s grid."""
    n = min(len(mix), len(src))
    hop = max(1, int(round(hop_s * SR)))
    win = max(hop * 2, int(round(win_s * SR)))
    max_lag = max(8, int(round(search_s * SR)))
    step = max(1, int(round(LAG_STEP_S * SR)))
    n_fr = int(np.ceil(n / hop))
    lags = np.zeros(n_fr, float)
    pres = np.zeros(n_fr, float)
    lag = 0.0
    for i in range(n_fr):
        c = i * hop
        a0 = max(0, c - win // 2)
        a1 = min(n, a0 + win)
        if a1 - a0 < win // 2:
            lags[i] = lag
            # Carry the last presence rather than leave a hard 0 at the clip
            # tail (the centered window hangs off the end).
            pres[i] = pres[i - 1] if i else 0.0
            continue
        mw = mix[a0:a1]
        s0 = a0 - int(round(lag))
        s1 = s0 + (a1 - a0)
        if s0 < 0:
            sw = np.pad(src[0:max(0, s1)], (-s0, 0))
        elif s1 > len(src):
            sw = np.pad(src[s0:len(src)], (0, s1 - len(src)))
        else:
            sw = src[s0:s1]
        if len(sw) < len(mw):
            sw = np.pad(sw, (0, len(mw) - len(sw)))
        sw = sw[:len(mw)]
        dlag, z = gcc_phat_lag(mw, sw, max_lag)
        # Refine around the current lag + GCC residual using a short center hop.
        lag_c, nc = _refine_center_lag(mix, src, a0, a1, lag + dlag)
        if nc >= NC_ON:
            lag = lag + float(np.clip(lag_c - lag, -step, step))
            p = float(np.clip((nc - NC_ON) / (NC_FULL - NC_ON), 0.0, 1.0))
        else:
            p = 0.0
        lags[i] = lag
        pres[i] = p
    # light smoothing so a 1-hop jitter does not time-warp the reference
    if n_fr >= 5:
        k = np.array([1, 2, 3, 2, 1], float); k /= k.sum()
        pad = 2
        lags = np.convolve(np.pad(lags, (pad, pad), mode='edge'), k, mode='valid')
        pres = np.convolve(np.pad(pres, (pad, pad), mode='edge'), k, mode='valid')
    return lags, pres, hop


def apply_fixed_lag(y, lag):
    """Fractional delay; positive lag delays y (pads the start)."""
    y = np.asarray(y, float)
    if abs(lag) < 1e-9:
        return y.astype(np.float32, copy=False)
    if abs(lag - round(lag)) < 1e-9:
        lag_i = int(round(lag))
        if lag_i > 0:
            return np.concatenate([np.zeros(lag_i, dtype=np.float32), y.astype(np.float32)])[:len(y)]
        out = y[-lag_i:].astype(np.float32)
        if len(out) < len(y):
            out = np.pad(out, (0, len(y) - len(out)))
        return out[:len(y)]
    t = np.arange(len(y), dtype=float)
    return np.interp(t - lag, t, y, left=0.0, right=0.0).astype(np.float32)


def _norm_corr(mix, src):
    n = min(len(mix), len(src))
    if n < 16:
        return 0.0
    x = np.asarray(mix[:n], float)
    y = np.asarray(src[:n], float)
    x = x - x.mean()
    y = y - y.mean()
    den = float(np.linalg.norm(x) * np.linalg.norm(y))
    if den < 1e-12:
        return 0.0
    return float(np.dot(x, y) / den)


def _short_nc(mix, src, win_s=0.15):
    """Waveform corr in a short *center* hop. A 1 s lag window can contain
    ~1 ms of pitch-ride drift, which wipes out broadband corr at the edges
    but not at the center (where the lag is estimated)."""
    n = min(len(mix), len(src))
    win = min(n, max(16, int(win_s * SR)))
    mid = n // 2
    a0 = max(0, mid - win // 2)
    return _norm_corr(mix[a0:a0 + win], src[a0:a0 + win])


def _refine_center_lag(mix, src, a0, a1, lag0, search=32, win_s=0.15):
    """Search ±search samples around lag0 to maximise center-hop correlation.

    GCC on a 1 s window can be several samples off the instantaneous lag at
    the center; that is enough to destroy broadband waveform correlation.
    """
    cwin = min(a1 - a0, max(16, int(win_s * SR)))
    mid = (a0 + a1) // 2
    m0 = mid - cwin // 2
    m1 = m0 + cwin
    if m0 < 0 or m1 > len(mix):
        return float(lag0), 0.0
    mw = mix[m0:m1]
    best_c, best_l = -2.0, float(lag0)
    lo = int(round(lag0)) - int(search)
    hi = int(round(lag0)) + int(search) + 1
    for L in range(lo, hi):
        s0 = m0 - L
        s1 = s0 + cwin
        if s0 < 0 or s1 > len(src):
            continue
        c = _norm_corr(mw, src[s0:s1])
        if c > best_c:
            best_c, best_l = c, float(L)
    return best_l, best_c


def _stft(y):
    from scipy.signal import stft
    f, t, Z = stft(y, SR, nperseg=STFT_NPER, noverlap=STFT_NPER - STFT_HOP,
                    boundary=None, padded=False)
    return f, t, Z


def _band_masks(freqs):
    return {
        'bass': freqs < 150,
        'mids': (freqs >= 150) & (freqs < 4000),
        'highs': freqs >= 4000,
        'all': np.ones(len(freqs), bool),
    }


def _interp_to_hop(t_stft, val, n_out, hop, sr=SR):
    tt = (np.arange(n_out) + 0.5) * hop / sr
    return np.interp(tt, t_stft, val, left=val[0], right=val[-1])


def hold_presence(pres, hop_s, hold_s=GATE_HOLD_S, on_th=GATE_FORCE):
    """Latch a deck on once presence crosses on_th; keep it on for hold_s.

    Presence is a short-center-hop waveform correlation, so a brief lag-track
    lock loss (or a window hanging off the clip tail) can drop it below
    GATE_FORCE even when the source is still in the mix. Hard-zeroing the
    Wiener gain in those hops punches a hole that quality._reentry reads as
    an incoming ghost. Holding the gate on lets the filter keep estimating.
    A deck that has never crossed on_th (pre-roll / third track) stays off.
    """
    pres = np.asarray(pres, float)
    if pres.size == 0 or hold_s <= 0:
        return pres
    hold_hops = max(1, int(round(float(hold_s) / max(float(hop_s), 1e-6))))
    out = pres.copy()
    on = False
    remaining = 0
    for i, p in enumerate(pres):
        if p >= on_th:
            on = True
            remaining = hold_hops
            out[i] = p
        elif on and remaining > 0:
            remaining -= 1
            # Keep the solver in the on branch for the hold window.
            out[i] = max(p, on_th)
            if remaining == 0:
                on = False
        else:
            on = False
            out[i] = p
    return out


def adaptive_band_gains(mix, a, b, pres_a=None, pres_b=None, hop_s=HOP_S):
    """Per-band |gain| curves from a per-bin adaptive complex Wiener filter.

    Returns (gains, rec, times, hop, residual_frac_at_hop).
    """
    n = min(len(mix), len(a), len(b))
    mix, a, b = mix[:n], a[:n], b[:n]
    freqs, t_stft, Y = _stft(mix)
    _, _, A = _stft(a)
    _, _, B = _stft(b)
    F, T = Y.shape
    hop_out = max(64, int(hop_s * SR))
    n_fr = n // hop_out

    def to_frames(pres):
        if pres is None:
            return np.ones(T, float)
        # `pres` is on its own hop; interpolate onto STFT frames
        if np.isscalar(pres):
            return np.full(T, float(pres))
        tp = (np.arange(len(pres)) + 0.5) * (n / max(len(pres), 1)) / SR
        return np.clip(np.interp(t_stft, tp, np.asarray(pres, float), left=pres[0], right=pres[-1]), 0, 1)

    wa = to_frames(pres_a)
    wb = to_frames(pres_b)
    stft_hop_s = float(t_stft[1] - t_stft[0]) if len(t_stft) > 1 else (STFT_HOP / float(SR))
    wa = hold_presence(wa, stft_hop_s)
    wb = hold_presence(wb, stft_hop_s)

    R00 = np.zeros(F, np.float64)
    R11 = np.zeros(F, np.float64)
    R01 = np.zeros(F, np.complex128)
    r0 = np.zeros(F, np.complex128)
    r1 = np.zeros(F, np.complex128)
    Ga = np.zeros((F, T), np.complex128)
    Gb = np.zeros((F, T), np.complex128)
    res = np.zeros(T, float)
    lam = FORGET
    for t in range(T):
        Xa, Xb, Yt = A[:, t], B[:, t], Y[:, t]
        pa = float(wa[t])
        pb = float(wb[t])
        on_a = pa >= GATE_FORCE
        on_b = pb >= GATE_FORCE
        R00 = lam * R00 + (1 - lam) * (pa * np.abs(Xa) ** 2)
        R11 = lam * R11 + (1 - lam) * (pb * np.abs(Xb) ** 2)
        R01 = lam * R01 + (1 - lam) * (pa * pb * np.conj(Xa) * Xb)
        r0 = lam * r0 + (1 - lam) * (pa * np.conj(Xa) * Yt)
        r1 = lam * r1 + (1 - lam) * (pb * np.conj(Xb) * Yt)
        pwr = R00 + R11 + 1e-12
        ridge = RIDGE * pwr
        if on_a and on_b:
            det = (R00 + ridge) * (R11 + ridge) - np.abs(R01) ** 2
            det = np.where(np.abs(det) < 1e-18, 1e-18, det)
            ga = ((R11 + ridge) * r0 - R01 * r1) / det
            gb = ((R00 + ridge) * r1 - np.conj(R01) * r0) / det
        elif on_a:
            ga = r0 / (R00 + ridge)
            gb = np.zeros(F, np.complex128)
        elif on_b:
            ga = np.zeros(F, np.complex128)
            gb = r1 / (R11 + ridge)
        else:
            ga = np.zeros(F, np.complex128)
            gb = np.zeros(F, np.complex128)
        # Keep gains physically like a fader/EQ (non-negative real scale after
        # absorbing residual phase into the alignment). Report |G|; use complex G
        # for the residual.
        Ga[:, t] = ga
        Gb[:, t] = gb
        fit = ga * Xa + gb * Xb
        num = np.sum(np.abs(Yt - fit) ** 2)
        den = np.sum(np.abs(Yt) ** 2) + 1e-12
        res[t] = float(num / den)

    mag_a = np.abs(Ga)
    mag_b = np.abs(Gb)
    # energy-weighted |G| in each band, per STFT frame, then onto hop grid
    eA = np.abs(A) ** 2
    eB = np.abs(B) ** 2
    eY = np.abs(Y) ** 2
    masks = _band_masks(freqs)
    gains = {k: {'a': np.zeros(n_fr), 'b': np.zeros(n_fr)} for k in masks}

    def weighted(mag, energy, mask, t):
        w = energy[mask, t]
        if float(w.sum()) < 1e-18:
            return 0.0
        return float(np.clip(np.dot(mag[mask, t], w) / (w.sum() + 1e-18), 0.0, 3.0))

    ga_t = {k: np.zeros(T) for k in masks}
    gb_t = {k: np.zeros(T) for k in masks}
    for t in range(T):
        for k, mask in masks.items():
            ga_t[k][t] = weighted(mag_a, eA, mask, t)
            gb_t[k][t] = weighted(mag_b, eB, mask, t)

    for k in masks:
        ga = D._smooth(_interp_to_hop(t_stft, ga_t[k], n_fr, hop_out))
        gb = D._smooth(_interp_to_hop(t_stft, gb_t[k], n_fr, hop_out))
        gains[k]['a'] = np.clip(ga, 0.0, 3.0)
        gains[k]['b'] = np.clip(gb, 0.0, 3.0)

    residual = _interp_to_hop(t_stft, res, n_fr, hop_out)
    rec = np.zeros(n, np.float32)
    times = (np.arange(n_fr) + 0.5) * hop_out / SR
    return gains, rec, times, hop_out, residual


def fit_gains(mix, a, b, mode_name=None, hop_s=HOP_S):
    """Fit per-deck per-band gains. Returns gains, rec, times, hop, meta."""
    mode_name = mode_name or mode()
    meta = dict(mode=mode_name, residual=None, lag_a=None, lag_b=None,
                pres_a=None, pres_b=None)
    if mode_name == 'ls':
        gains, rec, times, hop = D.band_gains(mix, a, b, hop_s=hop_s)
        return gains, rec, times, hop, meta

    la, pa, lhop = lag_track(mix, a)
    lb, pb, _ = lag_track(mix, b)
    a2 = apply_lag_track(a, la, lhop)
    b2 = apply_lag_track(b, lb, lhop)
    meta.update(lag_a=la, lag_b=lb, pres_a=pa, pres_b=pb, lag_hop=lhop)
    if mode_name == 'lag_nnls':
        gains, rec, times, hop = D.band_gains(mix, a2, b2, hop_s=hop_s)
        # still report a coarse residual from the NNLS reconstruction
        n = min(len(mix), len(rec))
        # residual at hop resolution via frame energy
        hop = hop
        n_fr = n // hop
        res = np.zeros(n_fr, float)
        for i in range(n_fr):
            sl = slice(i * hop, (i + 1) * hop)
            den = float(np.dot(mix[sl], mix[sl])) + 1e-12
            err = mix[sl] - rec[sl]
            res[i] = float(np.dot(err, err) / den)
        meta['residual'] = res
        return gains, rec, times, hop, meta

    gains, rec, times, hop, residual = adaptive_band_gains(
        mix, a2, b2, pres_a=pa, pres_b=pb, hop_s=hop_s)
    meta['residual'] = residual
    return gains, rec, times, hop, meta



def refine_lag_local(mix, y, mix_t, win_s=REFINE_WIN_S, max_s=REFINE_MAX_S):
    """Kick-env lag refine on a short window around the locate hit.

    Refining on the whole overlap lets kicks from a later or earlier track
    pull the lag to the 1.25 s search cap, which then wrecks cancellation.
    A lag at the search cap is treated as a miss and left at 0.
    """
    if mix_t is None:
        return 0
    i0 = max(0, int((float(mix_t) - win_s / 2.0) * SR))
    i1 = min(len(mix), int((float(mix_t) + win_s / 2.0) * SR))
    if i1 - i0 < SR:
        return 0
    _, lag = D.refine_lag(mix[i0:i1], y[i0:i1], max_s=max_s)
    lag = 0 if lag is None else int(lag)
    cap = int(max_s * SR)
    if cap > 0 and abs(lag) >= cap - 256:
        return 0
    return lag


def infer_mixin(n_mix, mixin=None, sr=SR):
    """Listed mix-in, in seconds from the start of this clip.

    Standard corpus clips are 24 s pre + 40 s post. Wider clips (the 60 s
    stability test) are longer only before the mix-in, so the mix-in is
    `dur - 40`. Locating on that same 24+40 overlap is what keeps 24 s and
    60 s alignments the same.
    """
    if mixin is not None:
        return float(mixin)
    dur = n_mix / float(sr)
    if dur >= LOCATE_PRE + LOCATE_POST - 1.0:
        return dur - LOCATE_POST
    return LOCATE_PRE


def align_paths(pro, sa, sb, mixin=None):
    """Load the mix clip, locate + place both sources, refine lag.

    Locate and lag-refine run on the two-track overlap around the mix-in,
    not the whole clip, so a wider pre-roll (and a third track in it) cannot
    change the alignment.
    """
    import score
    mix = score._load(pro)
    mixin = infer_mixin(len(mix), mixin)
    dur = len(mix) / SR
    w0 = max(0.0, mixin - LOCATE_PRE)
    w1 = min(dur, mixin + LOCATE_POST)
    i0, i1 = int(round(w0 * SR)), int(round(w1 * SR))
    mix_w = mix[i0:i1]
    aligned = []
    locs = []
    for path in (sa, sb):
        src = score._load(path)
        loc = version_match.locate_in(mix_w, src)
        if loc.get('track_t') is None:
            return mix, None, locs
        loc = dict(loc)
        loc['mix_t'] = None if loc.get('mix_t') is None else float(loc['mix_t']) + w0
        loc['locate_w0'] = w0
        loc['mixin'] = mixin
        y = place_array(src, loc['track_t'], loc['mix_t'], len(mix))
        lag = refine_lag_local(mix, y, loc['mix_t'])
        y = apply_fixed_lag(y, lag)
        loc['refine_lag'] = int(lag)
        aligned.append(y)
        locs.append(loc)
        del src
    return mix, aligned, locs


def _start_unexplained_mask(high):
    """True only for a high-residual run that touches the start of the clip.

    Mid-clip residual spikes are noisy cancellation, not silence. Flooring
    those bars to -80 dB punches a hole that quality._reentry reads as an
    incoming ghost (at full, gone, then back). A high-residual tail is also
    left alone: flooring the last bars poisons the incoming "at full"
    reference that _reentry uses. Only a start-touching run is floored, so a
    third track in the pre-roll cannot become a fake early handoff.
    """
    high = np.asarray(high, bool)
    mask = np.zeros(high.shape, bool)
    n = int(high.size)
    i = 0
    while i < n and high[i]:
        mask[i] = True
        i += 1
    return mask


def deck_levels_from_gains(gains, hop, residual=None, max_bars=400):
    import corpus_v2_pipeline as CP
    dl = CP.per_bar_deck_levels(gains, hop, D, max_bars=max_bars)
    if dl is None:
        return None
    if residual is not None:
        res = np.asarray(residual, float)
        frames_per_bar = D.BAR_SEC * D.SR / float(hop)
        n = int(dl['n_bars'])
        bars = []
        for i in range(n):
            s = int(round(i * frames_per_bar))
            e = int(round((i + 1) * frames_per_bar))
            bars.append(round(float(np.mean(res[s:e])) if e > s and s < len(res) else 0.0, 4))
        dl['residual_frac'] = bars
        # Per-bar fit confidence, independent of the floor: 1 = the two refs
        # explain the bar, 0 = they explain none of it.
        dl['fit_confidence'] = [round(float(np.clip(1.0 - r, 0.0, 1.0)), 4) for r in bars]
        # High residual means the two references did not explain the mix
        # (a third track, or a locate miss). Floor only a start-touching
        # unexplained run; keep mid-clip and tail fitted levels and
        # surface the low confidence instead of inventing silence.
        high = [r > RESIDUAL_GATE for r in bars]
        floor_mask = _start_unexplained_mask(high)
        floor = -80.0
        for i, do_floor in enumerate(floor_mask):
            if do_floor:
                for band in ('all', 'bass', 'mids', 'highs', 'drums'):
                    if band in dl:
                        dl[band]['a'][i] = floor
                        dl[band]['b'][i] = floor
        dl['residual_gate'] = RESIDUAL_GATE
        dl['residual_floored'] = [bool(x) for x in floor_mask]
    return dl


def real_blend_paths(pro, sa, sb, mode_name=None):
    """Drop-in for corpus_v2_pipeline._real_blend_paths (does not write caches)."""
    import corpus_v2_pipeline as CP
    import real_blend
    try:
        mix, aligned, locs = align_paths(pro, sa, sb)
        if aligned is None:
            return dict(version=real_blend.VERSION, flagged=True, reason='source_locator_failed')
        gains, rec, times, hop, meta = fit_gains(mix, aligned[0], aligned[1], mode_name=mode_name)
        r = real_blend.assess(gains['all']['a'], gains['all']['b'], hop / D.SR, D.BAR_SEC)
        r['gains'] = CP._curve_summary(gains, times, hop, D)
        r['deck_sep'] = dict(mode=meta['mode'],
                             locate=[{k: loc.get(k) for k in ('z', 'cc', 'mix_t', 'track_t', 'refine_lag')}
                                     for loc in locs])
        try:
            swap = CP.bass_swap_bar_from_gains(gains, hop, D)
            r['bass_swap_bar'] = None if swap is None else round(float(swap), 2)
        except Exception:
            r['bass_swap_bar'] = None
        try:
            r['_deck_levels'] = deck_levels_from_gains(gains, hop, residual=meta.get('residual'))
        except Exception:
            r['_deck_levels'] = None
        return r
    except Exception as e:
        return dict(version=real_blend.VERSION, flagged=True, reason='measurement_failed',
                    error=str(e)[-200:])

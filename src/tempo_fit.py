"""Local tempo fit for the grid checks (G1, test_global_grid_no_drift). Prepared 2026-11-28 BEHIND A FLAG: nothing imports this until GRID_TEMPO_FIT=1
(see src/patches/grid_tempo_fit.md). Reason: the rigid 174.000 BPM grid fails by construction on pro sets that sit at 172-178 or drift
(he/g1_summary.json: 46% of pro windows fail on 6 of 8 sets, 2% on the two that really sit at 174).
  fit_tempo(on, fr)           -> (centres_s, bpm)   comb-score tempo per 2-min chunk (60 s hop), searched 165-180 BPM, 0.02 BPM steps
  windows(on, fr, ...)        -> list of (t_start, per_s, nb_bars_s) 2-bar windows laid out with the LOCAL tempo
  g1_series(on, fr, beat_phase) -> dict(dev=[ms off the local grid], jump=[ms between adjacent windows], beatless=n)
The local grid is the median phase of the +-NEIGH windows around each window (so a fixed-tempo mix gives the old global-grid number and a mix
at 176 or drifting 172->176 is judged against its own tempo, not against 174). Real phase slips (a 2-bar jump > 8 ms or a bad blend > 15 ms off its neighbours) still fire."""
import numpy as np
LO, HI, STEP = 165.0, 180.0, 0.02; CHUNK_S, HOP_S = 120, 60; NEIGH = 12
def _score(seg, fr, bpm):
    per = 60.0 / bpm / 4 * fr  # 16th in frames (fractional)
    idx = np.arange(len(seg)); ph = (idx % per) / per; b = np.fmin((ph * 24).astype(int), 23)
    m = np.bincount(b, weights=seg, minlength=24) / np.maximum(np.bincount(b, minlength=24), 1)
    return float(m.max() / (m.mean() + 1e-9))
def fit_tempo(on, fr):
    cs, bp = [], []; grid = np.arange(LO, HI + 1e-9, STEP)
    for s in np.arange(0, max(1, len(on) / fr - CHUNK_S + 1), HOP_S):
        seg = on[int(s * fr):int((s + CHUNK_S) * fr)]
        if len(seg) < 30 * fr or seg.max() <= 0: continue
        sc = np.array([_score(seg, fr, g) for g in grid]); cs.append(s + CHUNK_S / 2); bp.append(float(grid[int(np.argmax(sc))]))
    if not bp: return np.array([0.0]), np.array([174.0])
    k = np.array(bp); sm = np.array([np.median(k[max(0, i - 1):i + 2]) for i in range(len(k))]); return np.array(cs), sm
def windows(on, fr, cs, bp):
    dur = len(on) / fr; t = 0.0; out = []
    while t < dur - 6:
        T = float(np.interp(t, cs, bp)); beat = 60.0 / T; out.append((t, beat / 4, 8 * beat)); t += 8 * beat
    return out
def g1_series(on, fr, beat_phase, cs=None, bp=None):
    if cs is None: cs, bp = fit_tempo(on, fr)
    W = windows(on, fr, cs, bp); ph = []
    for t, per, ln in W:
        seg = on[int(t * fr):int((t + ln) * fr)]; ph.append(beat_phase(seg, fr=fr, per=per, nb=2))
    p = np.array([np.nan if x is None else x for x in ph], float); pers = np.array([w[1] * 1000 for w in W]); dev = []; jump = []; prev = None
    for i in range(len(p)):
        if np.isnan(p[i]): prev = None; continue
        nb = p[max(0, i - NEIGH):i + NEIGH + 1]; nb = nb[~np.isnan(nb)]
        ref = np.angle(np.mean(np.exp(1j * 2 * np.pi * (nb / pers[i])))) / (2 * np.pi) * pers[i]
        dev.append(abs(((p[i] - ref + pers[i] / 2) % pers[i]) - pers[i] / 2))
        if prev is not None: dj = abs(p[i] - prev[0]); jump.append(min(dj, pers[i] - dj))
        prev = (p[i],)
    return dict(dev=dev, jump=jump, beatless=int(np.isnan(p).sum()), n=len(p), tempo=[(float(a), float(b)) for a, b in zip(cs, bp)][::5])

def grid_windows(on, fr, beat_phase, cs=None, bp=None):
    """Same quantities as the rigid G1 / global-grid blocks, on the fitted local tempo: list of dict(t, dev_ms, jump_ms|None, phase_ms|None) per 2-bar window.
    guardrails G1: fail when dev_ms > G1_abs_ms or jump_ms > G1_jit_ms; test_global_grid_no_drift: bad when dev_ms > TOL_DRIFT_MS in more than 3% of windows."""
    if cs is None: cs, bp = fit_tempo(on, fr)
    W = windows(on, fr, cs, bp); ph = [beat_phase(on[int(t * fr):int((t + ln) * fr)], fr=fr, per=per, nb=2) for t, per, ln in W]
    p = np.array([np.nan if x is None else x for x in ph], float); pers = np.array([w[1] * 1000 for w in W]); out = []; prev = None
    for i, (t, per, ln) in enumerate(W):
        if np.isnan(p[i]): out.append(dict(t=t, dev_ms=None, jump_ms=None, phase_ms=None)); prev = None; continue
        nb = p[max(0, i - NEIGH):i + NEIGH + 1]; nb = nb[~np.isnan(nb)]; z = np.exp(1j * 2 * np.pi * nb / pers[i]); ref = np.angle(z.mean()) / (2 * np.pi) * pers[i]
        dev = abs(((p[i] - ref + pers[i] / 2) % pers[i]) - pers[i] / 2); jump = None
        if prev is not None: dj = abs(p[i] - prev); jump = min(dj, pers[i] - dj)
        out.append(dict(t=t, dev_ms=float(dev), jump_ms=None if jump is None else float(jump), phase_ms=float(p[i]))); prev = p[i]
    return out

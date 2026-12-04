"""RESID_SYNC (research prototype 2026-12-04, separate script, OFF by default; no engine/default/rules.json/threshold change).

Two things, both aimed at the beat-sync flam blocker and NIGHTLY_2026-12-03 Next (2):
1. Sub-ms residual inter-deck drum lag per overlap bar: kick (30-150 Hz) + snare (1.5-5 kHz) onset-strength envelopes at a
   16-sample hop (0.36 ms), cross-correlated per bar with PHAT-style spectral whitening (Knapp & Carter 1976 GCC) and the
   three-point parabolic peak refinement used for sub-sample time-delay estimation. A bar counts only if its normalised peak
   is >= PEAK_MIN; the blend gets an explicit 3-state verdict:
      'aligned'    >= MIN_BARS confident bars, cluster median |lag| <  LOCK_MIN_MS (15, unchanged)
      'clash'      >= MIN_BARS confident bars, cluster median |lag| >= LOCK_MIN_MS
      'unverified' otherwise (too few confident bars / no tight cluster)  <- today's finephase.confident_lag returns None here too,
                   and the beat_clash check then treats it as clean. This script never maps 'unverified' to clean.
2. Residual nudge: shift the incoming deck by the measured residual (fractional sample, whole crop) and re-measure,
   so the before/after inter-deck lag is measured on the same audio. The blend audio is the crop_decks render (deck A + deck B).
usage: resid_sync.py <meta.json> <out.json> [blend,ids]
"""
import json, os, sys, numpy as np
_ARGV_ABS = [os.path.abspath(a) if a.endswith('.json') else a for a in sys.argv]   # paths resolved before chdir
sys.path.insert(0, '/workspace/mixes/src2'); os.chdir('/workspace/mixes/src2')
from scipy.signal import butter, sosfiltfilt
import blend_diag as BD, finephase as FP, engine as E
SR = 44100; HOP = 16; FR = SR / HOP
PEAK_MIN = float(os.environ.get('RESID_PEAK_MIN', 0.35)); MIN_BARS = 3; CLUSTER = 8.0; SEARCH_MS = 90.0
ORIG = BD.crop_decks; CACHE = {}
def cached(M, i, *a, **k):
    key = (id(M), i)
    if key not in CACHE: CACHE[key] = ORIG(M, i, *a, **k)
    return CACHE[key]
BD.crop_decks = cached

def env(m):
    out = 0
    for lo, hi in ((30, 150), (1500, 5000)):
        z = sosfiltfilt(butter(4, [lo, hi], 'band', fs=SR, output='sos'), m)
        n = len(z) // HOP; e = np.log1p(1e3 * np.sqrt((z[:n * HOP].reshape(n, HOP) ** 2).mean(1)))
        d = np.maximum(np.diff(e, prepend=e[:1]), 0); out = out + d / (d.std() + 1e-9)
    return out

def bar_lag(ea, eb, k):
    """A-minus-B lag in ms (+ = A late), sub-hop via parabola; (lag, peak) or (nan, peak)."""
    i0, i1 = int(k * E.BS / HOP), int((k + 1) * E.BS / HOP)
    x, y = ea[i0:i1] - ea[i0:i1].mean(), eb[i0:i1] - eb[i0:i1].mean()
    n = min(len(x), len(y))
    if n < 64 or x.std() < 1e-6 or y.std() < 1e-6: return np.nan, 0.0
    x, y = x[:n] * np.hanning(n), y[:n] * np.hanning(n)
    N = 1 << int(np.ceil(np.log2(2 * n)))
    X, Y = np.fft.rfft(x, N), np.fft.rfft(y, N); R = X * np.conj(Y)
    w = np.abs(R) ** 0.7 + 1e-9                       # partial PHAT (beta=0.7) keeps envelope peaks sharp but robust
    cc = np.fft.irfft(R / w, N); L = int(SEARCH_MS / 1000 * FR)
    c = np.concatenate([cc[-L:], cc[:L + 1]])          # lags -L..L
    i = int(np.argmax(c)); pk = float(c[i] / (np.sqrt((np.abs(R / w) ** 2).sum() / N * 0 + 1) * 1))  # raw
    # normalised plain correlation at that lag as the confidence (comparable across bars)
    j = i - L; a = x[max(0, j):n + min(0, j)]; b = y[max(0, -j):n - max(0, j)]
    conf = float(np.dot(a, b) / (np.linalg.norm(x) * np.linalg.norm(y) + 1e-12))
    if i in (0, len(c) - 1): return np.nan, conf
    d = c[i - 1] - 2 * c[i] + c[i + 1]; delta = 0.5 * (c[i - 1] - c[i + 1]) / d if abs(d) > 1e-12 else 0.0
    return (j + float(np.clip(delta, -1, 1))) * 1000 / FR, conf

def verdict(lags, confs):
    v = [l for l, c in zip(lags, confs) if np.isfinite(l) and c >= PEAK_MIN]
    if len(v) < MIN_BARS: return 'unverified', None, len(v)
    best = max(v, key=lambda c0: sum(abs(x - c0) <= CLUSTER for x in v)); cl = [x for x in v if abs(x - best) <= CLUSTER]
    if len(cl) < MIN_BARS or len(cl) < 0.5 * len(v): return 'unverified', None, len(v)
    lag = float(np.median(cl))
    return ('clash' if abs(lag) >= FP.LOCK_MIN_MS else 'aligned'), lag, len(v)

def shift(y, ms):
    """delay y by ms (fractional, linear interp); positive ms = later."""
    s = ms / 1000 * SR; t = np.arange(len(y)) - s
    return np.stack([np.interp(t, np.arange(len(y)), y[:, c], left=0, right=0) for c in range(y.shape[1])], 1).astype(np.float32)

def fold(e, bars):
    n = int(E.BS / HOP); out = np.zeros(n); c = 0
    for k in bars:
        i0 = int(round(k * E.BS / HOP))
        if i0 + n <= len(e): out += e[i0:i0 + n]; c += 1
    return out / max(c, 1), c

def fold_lag(ea, eb, bars):
    """Bar-synchronous folded kick+snare templates -> circular xcorr within +-SEARCH_MS, parabolic peak. (lag ms, corr)"""
    fa, ca = fold(ea, bars); fb, cb = fold(eb, bars)
    if ca < 2 or fa.std() < 1e-9 or fb.std() < 1e-9: return np.nan, 0.0
    fa, fb = fa - fa.mean(), fb - fb.mean(); n = len(fa)
    cc = np.fft.irfft(np.fft.rfft(fa) * np.conj(np.fft.rfft(fb)), n) / (np.linalg.norm(fa) * np.linalg.norm(fb))
    L = int(SEARCH_MS / 1000 * FR); idx = np.r_[n - L:n, 0:L + 1]; c = cc[idx]
    i = int(np.argmax(c))
    if i in (0, len(c) - 1): return np.nan, float(c[i])
    d = c[i - 1] - 2 * c[i] + c[i + 1]; delta = 0.5 * (c[i - 1] - c[i + 1]) / d if abs(d) > 1e-12 else 0.0
    return (i - L + float(np.clip(delta, -1, 1))) * 1000 / FR, float(c[i])

FOLD_CORR_MIN = float(os.environ.get('RESID_FOLD_CORR_MIN', 0.3)); HALF_AGREE_MS = 5.0
def measure_fold(yA, yB, bars):
    """3-state verdict from folded templates: all bars, plus even/odd split halves that must agree within HALF_AGREE_MS."""
    from scipy.ndimage import gaussian_filter1d
    ea, eb = [gaussian_filter1d(env(y.mean(1)), 1.0 * FR / 1000) for y in (yA, yB)]
    bars = list(bars)
    if len(bars) < 2 * MIN_BARS // 2 + 1:
        return dict(state='unverified', why='too_few_bars', lag_ms=None, n=len(bars))
    lag, c = fold_lag(ea, eb, bars); l1, c1 = fold_lag(ea, eb, bars[0::2]); l2, c2 = fold_lag(ea, eb, bars[1::2])
    r = dict(lag_ms=None if not np.isfinite(lag) else round(lag, 2), corr=round(c, 3), halves=[None if not np.isfinite(x) else round(x, 2) for x in (l1, l2)], n=len(bars))
    if not (np.isfinite(lag) and np.isfinite(l1) and np.isfinite(l2)) or c < FOLD_CORR_MIN or abs(l1 - l2) > HALF_AGREE_MS:
        r.update(state='unverified', why='low_corr' if c < FOLD_CORR_MIN else 'halves_disagree_or_edge'); return r
    r['state'] = 'clash' if abs(lag) >= FP.LOCK_MIN_MS else 'aligned'; return r

INJ_MS = 10.0; INJ_TOL = 3.0
def measure_inj(yA, yB, bars):
    """Injection self-check: the estimate must track a known +-INJ_MS shift of deck B (within INJ_TOL) and the even/odd
    halves must agree within 2*HALF_AGREE_MS; otherwise 'unverified'. Never maps unverified to aligned."""
    r = measure_fold(yA, yB, bars); r.pop('state', None); r.pop('why', None)
    if r.get('lag_ms') is None:
        r.update(state='unverified', why='no_peak'); return r
    got = []
    for inj in (INJ_MS, -INJ_MS):
        q = measure_fold(yA, shift(yB, inj), bars); got.append(q.get('lag_ms'))
    r['inj'] = got
    ok = all(g is not None for g in got) and abs((r['lag_ms'] - got[0]) - INJ_MS) <= INJ_TOL and abs((got[1] - r['lag_ms']) - INJ_MS) <= INJ_TOL
    h = r.get('halves') or [None, None]
    halves_ok = None not in h and abs(h[0] - h[1]) <= 2 * HALF_AGREE_MS
    if not ok: r.update(state='unverified', why='fails_injection'); return r
    if not halves_ok: r.update(state='unverified', why='halves_disagree'); return r
    r['state'] = 'clash' if abs(r['lag_ms']) >= FP.LOCK_MIN_MS else 'aligned'; return r

def measure(yA, yB, bars):
    ea, eb = env(yA.mean(1)), env(yB.mean(1)); L, C = [], []
    for k in bars:
        l, c = bar_lag(ea, eb, k); L.append(l); C.append(c)
    st, lag, n = verdict(L, C)
    return dict(state=st, lag_ms=None if lag is None else round(lag, 2), n_conf=n, bars=[None if not np.isfinite(l) else round(l, 2) for l in L], conf=[round(c, 2) for c in C])

def run(meta, blends=None):
    M = json.load(open(meta)); rows = []
    for i in (blends if blends is not None else range(len(M['trans']))):
        t = M['trans'][i]
        try:
            off, rep = FP.measure_blend_lag(M['decks'], M['trans'], i)
            s0, yA, yB = BD.crop_decks(M, i)
            s, e = int(float(t['start_bar']) - s0), int(float(t['end_bar']) - s0)
            ov = list(range(max(0, s), min(e, int(len(yA) / E.BS) - 1)))
            # same bar set as the official measure when it found one, else the whole overlap
            use = [b - s0 for b in rep['bars']] if rep.get('bars') else ov
            if os.environ.get('RESID_CLIPS'): np.save(f"/tmp/rs_{os.path.basename(meta)[:-10]}_{i}.npy", np.stack([yA, yB]))
            before = measure_inj(yA, yB, ov); before_bar = measure(yA, yB, use)
            row = dict(blend=i, a=t['a'], b=t['b'], official_lag=off, official_n=rep.get('n'), official_offs=rep.get('offs'), before=before, before_perbar=before_bar)
            if before['state'] == 'clash':
                yB2 = shift(yB, before['lag_ms'])      # B late by lag -> + lag (A-minus-B) closes
                row['after'] = measure_inj(yA, yB2, ov)
                CACHE[(id(M), i)] = (s0, yA, yB2); off2, rep2 = FP.measure_blend_lag(M['decks'], M['trans'], i); CACHE[(id(M), i)] = (s0, yA, yB)
                row['after_official'] = off2; row['after_official_offs'] = rep2.get('offs')
            rows.append(row)
        except Exception as ex:
            rows.append(dict(blend=i, a=t['a'], b=t['b'], error=f'{type(ex).__name__}: {ex}'[-300:]))
        CACHE.clear(); print(json.dumps(rows[-1], default=float)[:400], flush=True)
    return rows

if __name__ == '__main__':
    A = _ARGV_ABS; bl = [int(x) for x in A[3].split(',')] if len(A) > 3 else None
    rows = run(A[1], bl)
    json.dump(dict(meta=A[1], peak_min=PEAK_MIN, rows=rows, doc=__doc__), open(A[2], 'w'), indent=1, default=float)

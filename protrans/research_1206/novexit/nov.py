"""Foote checkerboard novelty on per-bar track features (research 2026-12-06; read-only on src2/st).
Foote, "Automatic audio segmentation using a measure of audio novelty", ICME 2000; switch-point novelty rule from
Zehren, Alunno & Bientinesi (CMJ 2022 / Signals 2024). Features per bar: all/low/hat/voc/drums dB from st/<id>.json.
novelty(n) = change between bars n-1 and n (a boundary *at* bar n)."""
import json, os, functools, numpy as np
ST = '/workspace/mixes/src2/st'; COLS = ('all', 'low', 'hat', 'voc', 'drums')
def kernel(L):
    i = np.arange(-L, L) + 0.5; g = np.exp(-0.5 * (i / (0.5 * L)) ** 2); s = np.sign(i)
    return np.outer(s, s) * np.outer(g, g)
@functools.lru_cache(maxsize=4096)
def curves(yt):
    p = os.path.join(ST, f'{yt}.json')
    if not yt or not os.path.exists(p): return None
    try: b = json.load(open(p))['bar']
    except Exception: return None
    F = np.array([np.clip(np.nan_to_num(np.array(b.get(c) or [], float), nan=-60), -60, 0) for c in COLS if b.get(c)]).T
    if F.ndim != 2 or len(F) < 24: return None
    n0 = len(F); live = np.where(F[:, 0] > -50)[0]          # trim leading/trailing silence (it would swamp the novelty scale)
    if len(live) < 24: return None
    a0, a1 = int(live[0]), int(live[-1]) + 1; F = F[a0:a1]
    F = (F - F.mean(0)) / (F.std(0) + 1e-6)
    D = ((F[:, None, :] - F[None, :, :]) ** 2).sum(-1); S = -D   # similarity = negative squared distance
    n = len(F); out = {}
    for L in (4, 8):
        K = kernel(L); Sp = np.pad(S, L, mode='edge'); nv = np.zeros(n)
        for t in range(n): nv[t] = (K * Sp[t:t + 2 * L, t:t + 2 * L]).sum()
        nv = np.maximum(nv, 0); nv = np.clip(nv / (np.percentile(nv, 98) + 1e-9), 0, 1.5)
        full = np.zeros(n0); full[a0:a1] = nv; out[L] = full
    nv = out[8]; n = n0
    pk = [t for t in range(2, n - 2) if nv[t] >= 0.25 and nv[t] == nv[max(0, t - 4):t + 5].max()]
    out['peaks'] = np.array(pk, int); out['n'] = n
    return out
def at(c, L, bar):
    b = int(round(bar)); return float(c[L][b]) if c is not None and 0 <= b < c['n'] else np.nan
def pdist(c, bar):
    if c is None or not len(c['peaks']): return np.nan
    d = bar - c['peaks']; return float(d[np.argmin(np.abs(d))])
def win_max(c, a, b):
    if c is None: return np.nan
    a, b = max(0, int(a)), min(c['n'], int(b) + 1); return float(c[8][a:b].max()) if b > a else np.nan

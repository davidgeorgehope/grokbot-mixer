"""AUDIO OVERLAY term of PRO SIMILARITY (repeatable; band-power render, no audio IO at grade time).
For one pair we 'play' our blend over the pair's real source audio and line it up with the pro's real mix audio:
  - time alignment on the outgoing track: A plays exactly where the pro had it (A bar at clip bar j = pro exit bar at the
    listed mix-in + (j - mix-in bar)), so our blend starts at the clip bar where the pro was on A bar `exit`; B enters there
    at `cue`. Before our start A plays alone, after start+X B plays alone.
  - each deck's level per bar and band = pro solo calibration (deck_levels, measured from the pro's mix) + our fader and
    low/mid/high knob lanes (band_eq.build_lanes from the 32 curve params, crossfader cross at X/2)
  - mix power per bar and band = sum over decks of 10^((source dB + gain dB)/10)  (incoherent sum: no phase)
Distance over the window [entry-4, entry+max(X, pro X)+4] clipped to the clip, each value floored 50 dB under the pro's
window peak: d_band = mean |dB diff| over 3 bands, d_mel = mean |dB diff| over 32 log-mel bins."""
import json, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); M = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import band_eq_frozen as BE
BAR = 1.3793; NMEL = 32; FLOOR = 50.0; PAD = 4
BANDS = ('bass', 'mids', 'highs')


from overlay_feats import MEL_BAND  # mel bin -> DJ band by centre frequency (same file computed the features)


def load(data_dir):
    pairs = json.load(open(os.path.join(data_dir, 'pairs.json')))
    src, out = {}, {}
    for pid, p in pairs.items():
        if not p.get('dl') or p.get('ob') is None or p.get('ib') is None: continue
        fa, fb, fp = (os.path.join(data_dir, 'src', f"{p['a']}.npz"), os.path.join(data_dir, 'src', f"{p['b']}.npz"),
                      os.path.join(data_dir, 'pro', f'{pid}.npz'))
        if not (os.path.exists(fa) and os.path.exists(fb) and os.path.exists(fp)): continue
        for y, f in ((p['a'], fa), (p['b'], fb)):
            if y not in src: z = np.load(f); src[y] = (z['band'].astype(float), z['mel'].astype(float))
        z = np.load(fp); dl = p['dl']; n = int(dl['n_bars']); je = float(p['mixin']) / BAR
        A = np.array([dl[b]['a'][:n] for b in BANDS], float); B = np.array([dl[b]['b'][:n] for b in BANDS], float)
        k0 = max(2, int(je) - 2); solo_a = np.median(A[:, :k0], 1); solo_b = np.median(B[:, -max(2, min(8, n - int(je) - 8)):], 1)
        q = BE.quality(dl) if dl else {}; xc = q.get('fader_cross')
        out[pid] = dict(xc=None if xc is None else float(xc), dj=p.get('dj'), pro=(z['band'].astype(float), z['mel'].astype(float)), A=src[p['a']], B=src[p['b']], je=je,
                        ob=float(p['ob']), ib=float(p['ib']), sa=p['sa'], sb=p['sb'], dlA=A, dlB=B, solo=(solo_a, solo_b))
    return out


def _at(S, pos):
    """source features at (fractional) track bars pos; -inf power outside the track."""
    i = np.round(pos).astype(int); ok = (i >= 0) & (i < len(S))
    v = np.full((len(pos), S.shape[1]), -200.0); v[ok] = S[i[ok]]
    return v


def lanes_db(params, X):
    """per-bar (rel to entry) dB gains: {'out': [3, X+1 bars], 'inn': ...} incl. channel fader, from the 32 params."""
    p = {f'{b}.{s}.{f}': float(v) for (b, s, f), v in zip(BE.PARAMS, params)}
    L = BE.build_lanes(p, 0.0, float(X), float(X) / 2.0)
    res = {}
    for side, key in (('out', 'out'), ('inn', 'inn')):
        g = np.array([q[1] for q in L[key]['gain']]); t = np.array([q[0] for q in L[key]['gain']])
        tb = np.arange(0, int(X)) + 0.5
        fad = np.interp(tb, t, g)
        res[side] = np.stack([20 * np.log10(np.maximum(fad * np.interp(tb, t, np.array([q[1] for q in L[key][BE.LANE[b]]])), 1e-6))
                              for b in BANDS])
    return res


def render(c, ex, cue, X, gains):
    """band [n,3] and mel [n,32] power dB of our blend on the pro clip's bar grid.
    gains: lanes_db() output, or 'actual' = the pro's measured per-bar deck levels (the pro's own render)."""
    n = len(c['pro'][0]); j = np.arange(n); je = c['je']; js = je + (ex - c['ob'])
    pa, pb = ex + (j - js), cue + (j - js)
    tot_b = np.zeros((n, 3)); tot_m = np.zeros((n, NMEL))
    for deck, pos, S in (('out', pa, c['A']), ('inn', pb, c['B'])):
        sb, sm = _at(S[0], pos), _at(S[1], pos)
        if isinstance(gains, str):
            dl = c['dlA'] if deck == 'out' else c['dlB']; m = min(n, dl.shape[1])
            G = np.full((3, n), -120.0); G[:, :m] = dl[:, :m]
        else:
            solo = c['solo'][0] if deck == 'out' else c['solo'][1]
            rel = np.full((3, n), 0.0 if deck == 'out' else -120.0)
            k = j - js  # bars since our blend start
            inb = (k >= 0) & (k < X)
            idx = np.clip(np.floor(k[inb]).astype(int), 0, int(X) - 1)
            rel[:, inb] = gains[deck][:, idx]
            if deck == 'out': rel[:, k >= X] = -120.0
            else: rel[:, k >= X] = 0.0
            G = solo[:, None] + rel
        tot_b += 10 ** ((sb + G.T) / 10)
        tot_m += 10 ** ((sm + G[MEL_BAND].T) / 10)
    db = lambda x: 10 * np.log10(np.maximum(x, 1e-12))
    return db(tot_b), db(tot_m)


def distance(c, rend, ex, X, pro_X):
    """window = our blend and the pro's blend (centred on the pro's fader cross; listed mix-in if unmeasured), +-PAD bars."""
    n = len(c['pro'][0]); js = c['je'] + (ex - c['ob']); pc = c['xc'] if c['xc'] is not None else c['je']; pX = pro_X or X
    lo = max(0, int(np.floor(min(js, pc - pX / 2))) - PAD); hi = min(n, int(np.ceil(max(js + X, pc + pX / 2))) + PAD)
    out = []
    for k in (0, 1):
        P = c['pro'][k][lo:hi]; R = rend[k][lo:hi]; fl = P.max() - FLOOR
        out.append(float(np.mean(np.abs(np.maximum(P, fl) - np.maximum(R, fl)))))
    return out  # [d_band, d_mel]

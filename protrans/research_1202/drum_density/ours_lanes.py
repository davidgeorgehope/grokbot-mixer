"""Ours, in the engine's own (knob) frame: per blend, bars where both decks' fader is within 6 dB of solo (fader_bf) and where
both decks' fader+highs knob is within 6 dB (highs_bf), plus the outgoing highs knob during the overlap (same rule as the pro probe)."""
import json, sys, numpy as np
def lane(d, k, bars):
    pts = (d.get('auto') or {}).get(k)
    if not pts: return np.ones(len(bars))
    b = np.array([p[0] for p in pts]); v = np.array([p[1] for p in pts])
    return np.interp(bars, b, v, left=v[0], right=v[-1])
def db(x): return 20 * np.log10(np.maximum(x, 1e-6))
def run(meta):
    M = json.load(open(meta)); out = []
    for i, t in enumerate(M['trans']):
        A, B = M['decks'][i], M['decks'][i + 1]; s, e = float(t['start_bar']), float(t['end_bar'])
        bars = np.arange(s, e) + 0.5
        ga, gb = db(lane(A, 'gain', bars)), db(lane(B, 'gain', bars)); ha, hb = db(lane(A, 'high', bars)), db(lane(B, 'high', bars))
        # crossfader too (the lanes ride on top of it when BAND_EQ is off)
        xs = t.get('xfader') or []
        if xs and not t.get('band_eq', {}).get('fader'):
            xb = np.array([p[0] for p in xs]); xv = np.array([p[1] for p in xs]); x = np.interp(bars, xb, xv)
            ga = ga + db(np.cos(x * np.pi / 2)); gb = gb + db(np.sin(x * np.pi / 2))
        fbf = int(np.sum((ga > -6) & (gb > -6))); hbf = int(np.sum((ga + ha > -6) & (gb + hb > -6)))
        cond = (ga > -6) & (gb > -12)
        hov = float(np.median(ha[cond])) if cond.sum() >= 2 else None
        out.append(dict(i=i, a=t['a'], b=t['b'], L=e - s, fader_bf=fbf, highs_bf=hbf, hi_ovl=hov))
    return out
if __name__ == '__main__':
    for nm, p in (('mix12', '/workspace/mixes/src2/mix12_meta.json'), ('mix11v4', '/workspace/mixes/src2/mix11_d_meta.json')):
        R = run(p); json.dump(R, open(f'ours_lanes_{nm}.json', 'w'))
        S = [r for r in R if 12 <= r['L'] <= 20]
        q = lambda k: np.percentile([r[k] for r in S if r[k] is not None], [25, 50, 75]).round(2)
        print(nm, 'N(12-20)', len(S), 'fader_bf', q('fader_bf'), 'highs_bf', q('highs_bf'), 'hi_ovl', q('hi_ovl'))
        print('   ', [ (r['i'], r['fader_bf'], r['highs_bf'], r['hi_ovl']) for r in S if r['a'] == '04459SswOpM'])

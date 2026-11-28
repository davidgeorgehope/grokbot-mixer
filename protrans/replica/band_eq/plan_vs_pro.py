#!/usr/bin/env python3
"""Plan-level pro-blend check (no audio): turn each blend's rendered lanes (deck gain x band knob) into per-bar deck band
levels, measure them with the SAME code used on the pro corpus (band_eq.quality / measure_knobs / param_vec), and compare
each parameter's distribution with the pro survivors. Also runs guardrails.x1_check on the plan.
usage: plan_vs_pro.py name=meta.json [name=meta.json ...]"""
import json, sys, numpy as np
sys.path[:0] = ['/workspace/mixes/src2', '/workspace/mixes/src']
import band_eq as B
PAD = 12


def lanes_dl(M, t):
    s, e = t['start_bar'], t['end_bar']; bars = np.arange(np.floor(s) - PAD, np.ceil(e) + PAD) + 0.5
    D = {d['id']: d for d in M['decks']}
    out = dict(n_bars=len(bars), bar_sec=M['bar_sec'])
    for band, lane in (('bass', 'low'), ('mids', 'mid'), ('highs', 'high')):
        out[band] = {}
        for side, did in (('a', t['a']), ('b', t['b'])):
            d = D[did]; au = d.get('auto') or {}
            def at(name):
                pts = au.get(name)
                return np.ones_like(bars) if not pts else np.interp(bars, [p[0] for p in pts], [p[1] for p in pts])
            g = at('gain') * at(lane) * ((bars >= d['start_bar']) & (bars < d['end_bar']))
            out[band][side] = list(20 * np.log10(np.maximum(g, 1e-8)))
    out['all'] = {s_: list(10 * np.log10(np.mean([10 ** (np.array(out[b][s_]) / 10) for b in B.BANDS], 0))) for s_ in 'ab'}
    return out


def x1_check():
    """guardrails.py is a script (parses argv, loads audio at import): compile only its x1_check function."""
    import ast
    src = open('/workspace/mixes/src/guardrails.py').read(); tree = ast.parse(src)
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'x1_check')
    g = dict(np=np, __file__='/workspace/mixes/src/guardrails.py'); exec(compile(ast.Module([fn], []), 'guardrails.x1_check', 'exec'), g)
    return g['x1_check']


def ks(a, b):
    a, b = np.sort(a), np.sort(b); x = np.r_[a, b]
    return float(np.max(np.abs(np.searchsorted(a, x, 'right') / len(a) - np.searchsorted(b, x, 'right') / len(b))))


def main():
    names = ['.'.join(p) for p in B.PARAMS]
    pro = np.array([B.param_vec(r['k']) for r in B.corpus_rows()])
    rep = {}
    for arg in sys.argv[1:]:
        tag, path = arg.split('=', 1); M = json.load(open(path))
        V, obs = [], 0
        for t in M['trans']:
            k = B.measure_knobs(lanes_dl(M, t))
            if k is None:
                continue
            obs += bool(k['q']['observed']); V.append(B.param_vec(k))
        V = np.array(V)
        fails = []
        x1_check()(M, lambda *a: fails.append(a[-1]), M['bar_sec'])
        r = dict(n_blends=len(M['trans']), measured=len(V), handoff_observed=obs, x1_fails=len(fails), x1_examples=fails[:4], params={})
        for j, n in enumerate(names):
            v = V[:, j][~np.isnan(V[:, j])]; p = pro[:, j][~np.isnan(pro[:, j])]
            if len(v) < 3:
                r['params'][n] = dict(n=len(v)); continue
            r['params'][n] = dict(n=len(v), median=round(float(np.median(v)), 2), iqr=round(float(np.subtract(*np.percentile(v, [75, 25]))), 2),
                                  n_distinct=int(len(np.unique(np.round(v, 1)))), pro_median=round(float(np.median(p)), 2),
                                  pro_iqr=round(float(np.subtract(*np.percentile(p, [75, 25]))), 2), ks_vs_pro=round(ks(v, p), 3))
        rep[tag] = r
    keys = ['bass.pair.swap_vs_fader', 'bass.pair.both_full_bars', 'bass.out.end_db', 'bass.inn.start_db', 'mids.out.end_db', 'mids.inn.start_db',
            'highs.out.end_db', 'highs.inn.start_db', 'fader.out.hold_db', 'fader.out.centre_rel', 'fader.inn.hold_db', 'fader.inn.centre_rel']
    for tag, r in rep.items():
        print(tag, {k: r[k] for k in ('n_blends', 'measured', 'handoff_observed', 'x1_fails')}, r['x1_examples'][:2])
    print(f"{'param':28s}" + ''.join(f'{t:>34s}' for t in rep) + '   pro median/iqr')
    for k in keys:
        row = f'{k:28s}'
        for t, r in rep.items():
            q = r['params'].get(k, {})
            row += f"{('med %s iqr %s ks %s' % (q.get('median'), q.get('iqr'), q.get('ks_vs_pro'))):>34s}"
        q = next(iter(rep.values()))['params'].get(k, {})
        print(row + f"   {q.get('pro_median')}/{q.get('pro_iqr')}")
    ksm = {t: round(float(np.nanmean([q.get('ks_vs_pro', np.nan) for q in r['params'].values()])), 3) for t, r in rep.items()}
    print('mean KS vs pro over all params (lower = closer to pros):', ksm)
    json.dump(dict(report=rep, mean_ks=ksm), open('/workspace/mixes/protrans/replica/band_eq/plan_vs_pro.json', 'w'), indent=1, default=str)


if __name__ == '__main__':
    main()

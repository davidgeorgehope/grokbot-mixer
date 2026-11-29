#!/usr/bin/env python3
"""Paired per-blend comparison of two dev27 arms (joint_work/measure_dev27_<arm>.json): v2 vs pro (bootstrap CI, W/L/T at
0.5), fade-shape error and bass-handoff error vs the pro (eval_gate's measures on corpus_v2 deck_levels), lows-hole flags,
pumping and hard fails (fixed / new). usage: paired.py <base_arm> <test_arm>"""
import json, os, random, statistics as S, sys
sys.path[:0] = ['/workspace/mixes/protrans/replica', '/workspace/mixes/protrans']
import eval_gate as EG, hardcheck as HC
J = '/workspace/mixes/protrans/replica/joint_work'; KEEP = '/workspace/mixes/protrans/replica/band_eq/ab_src'
F = '/workspace/mixes/protrans/corpus_v2/features'


def errs(D, r):
    f = json.load(open(f"{F}/{r['id']}.json")); dl = f.get('deck_levels')
    meta = r['meta'] if os.path.exists(r['meta']) else os.path.join(KEEP, os.path.basename(r['meta']))
    od = HC.ours_decisions(meta, D['picks'][r['id']]['win'])
    if not dl or not dl.get('all'):
        return None, None
    s, da, db = EG.entry_from_curves(dl['all']['a'], dl['all']['b'])
    if s is None:
        return None, None
    sw = (f.get('pro_decision') or {}).get('bass_swap_bar')
    fe = HC.fade_err(od, da[s:].tolist(), db[s:].tolist())
    se = None if od['swap_after_entry'] is None or sw is None else abs(od['swap_after_entry'] - (sw - s))
    return fe, se


def main(a, b):
    A, B = (json.load(open(f'{J}/measure_dev27_{x}.json')) for x in (a, b))
    ra, rb = ({r['id']: r for r in D['rows'] if 'error' not in r} for D in (A, B)); ids = sorted(set(ra) & set(rb))
    d = [rb[i]['v2'] - ra[i]['v2'] for i in ids]; random.seed(0)
    bs = sorted(S.mean(random.choices(d, k=len(d))) for _ in range(5000))
    out = dict(n=len(ids), v2_a=round(S.mean(ra[i]['v2'] for i in ids), 2), v2_b=round(S.mean(rb[i]['v2'] for i in ids), 2),
               v2_delta=round(S.mean(d), 2), v2_median_delta=round(S.median(d), 2), ci95=[round(bs[125], 2), round(bs[4875], 2)],
               wlt=[sum(x > 0.5 for x in d), sum(x < -0.5 for x in d), sum(abs(x) <= 0.5 for x in d)])
    E = {i: (errs(A, ra[i]), errs(B, rb[i])) for i in ids}
    for k, nm in ((0, 'fade_err'), (1, 'swap_err')):
        p = [(ea[k], eb[k]) for ea, eb in E.values() if ea[k] is not None and eb[k] is not None]
        out[nm] = dict(n=len(p), a=round(S.mean(x for x, _ in p), 2), b=round(S.mean(y for _, y in p), 2),
                       better=sum(y < x - 0.25 for x, y in p), worse=sum(y > x + 0.25 for x, y in p))
    for flag, get in (('hard', lambda r: r['hc']['hard_fail']), ('pump', lambda r: r['hc']['pumping']), ('lows_hole', lambda r: r['lows_hole_flag'])):
        fa = {i for i in ids if get(ra[i])}; fb = {i for i in ids if get(rb[i])}
        out[flag] = dict(a=len(fa), b=len(fb), fixed=sorted(fa - fb), new=sorted(fb - fa))
    out['lows_hole_mean'] = [round(S.mean(ra[i]['lows_hole'] for i in ids), 2), round(S.mean(rb[i]['lows_hole'] for i in ids), 2)]
    out['pump_db_mean'] = [round(S.mean(ra[i]['hc']['pump_db'] for i in ids), 2), round(S.mean(rb[i]['hc']['pump_db'] for i in ids), 2)]
    out['per_blend'] = {i: dict(v2=[ra[i]['v2'], rb[i]['v2']], pump=[ra[i]['hc']['pump_db'], rb[i]['hc']['pump_db']],
                                hard=[ra[i]['hc']['hard_fail'], rb[i]['hc']['hard_fail']]) for i in ids}
    json.dump(out, open(f'/workspace/mixes/protrans/replica/band_eq/paired_{a}_{b}.json', 'w'), indent=1, default=float)
    print(json.dumps({k: v for k, v in out.items() if k != 'per_blend'}, indent=1, default=float))


if __name__ == '__main__':
    main(*sys.argv[1:3])

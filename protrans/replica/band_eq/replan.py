#!/usr/bin/env python3
"""Plan-level (no audio) re-plan of rendered blends with another BAND_EQ pack: load each rendered meta, re-run
band_eq.apply_engine on its decks/trans (pack from BAND_EQ_PACK), measure the planned lanes with the pro measure
(plan_vs_pro.lanes_dl -> measure_knobs -> param_vec) and compare with pros of similar measured length (KS per param).
usage: replan.py <glob of *_meta.json> [lo hi]"""
import copy, glob, json, os, sys, numpy as np
sys.path[:0] = ['/workspace/mixes/src2', '/workspace/mixes/protrans/replica/band_eq']
import band_eq as B, plan_vs_pro as PV, sections as S


def plan(meta_path, repack=True):
    M = json.load(open(meta_path))
    if repack:
        M = copy.deepcopy(M); t = M['trans'][0]
        if 'xfader_planned' in t:
            t['xfader'] = t['xfader_planned']
        def _lows(tid):
            st = json.load(open(f'/workspace/mixes/src2/st/{tid}.json'))
            if 'low' not in st['bar']:
                raise B.BandEqError(f'{tid}: no per-bar low-band energy')
            return st['bar']['low']
        B.apply_engine(M['decks'], M['trans'], S.get, env={}, lows_of=_lows)
    return M


def measure(M):
    k = B.measure_knobs(PV.lanes_dl(M, M['trans'][0]))
    return None if k is None else (k, B.param_vec(k))


if __name__ == '__main__':
    g = sys.argv[1]; lo, hi = (float(sys.argv[2]), float(sys.argv[3])) if len(sys.argv) > 3 else (24, 40)
    rows = B.corpus_rows(); pro = np.array([B.param_vec(r['k']) for r in rows]); L = np.array([r['k']['blend_bars'] for r in rows])
    pro = pro[(L >= lo) & (L <= hi)]
    names = ['.'.join(p) for p in B.PARAMS]
    for tag, repack in (('as_rendered', False), ('replanned', True)):
        V = [m[1] for m in (measure(plan(p, repack)) for p in sorted(glob.glob(g)) if 'dry' not in p) if m]; V = np.array(V)
        ks = {}
        for j, n in enumerate(names):
            v = V[:, j][~np.isnan(V[:, j])]; p_ = pro[:, j][~np.isnan(pro[:, j])]
            if len(v) >= 3 and len(p_) >= 3:
                ks[n] = (round(PV.ks(v, p_), 2), round(float(np.median(v)), 1), round(float(np.median(p_)), 1))
        print(tag, 'n', len(V), 'mean KS vs pros', round(float(np.mean([a for a, _, _ in ks.values()])), 3))
        for n in ('bass.pair.both_full_bars', 'bass.pair.swap_vs_fader', 'bass.out.end_db', 'mids.out.end_db', 'highs.out.end_db',
                  'fader.out.hold_db', 'fader.out.centre_rel', 'fader.inn.centre_rel'):
            print(f'   {n:26s} KS/ours/pro', ks.get(n))

#!/usr/bin/env python3
"""Re-run 19-pair 24s-vs-60s stability and the locally measurable quality rows
after the residual-gate mid-clip floor fix (issue #27)."""
from __future__ import annotations

import json
import os
import sys
import time
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bench_deck_sep as B


def _ghosts(rows, mode_key=None):
    n = 0
    for r in rows:
        block = r if mode_key is None else r.get(mode_key) or {}
        reasons = block.get('quality_reasons') or []
        if any('incoming ghost' in x for x in reasons):
            n += 1
    return n


def run_quality_ids(ids, modes=('ls', 'adaptive')):
    accs = B.load_accepted()
    out = []
    t0 = time.time()
    for i, rid in enumerate(ids, 1):
        acc = accs[rid]
        print(f'  quality [{i}/{len(ids)}] {rid}', flush=True)
        rec = dict(id=rid)
        for mode in modes:
            rec[mode] = B.measure_pair(acc, B.NARROW_PRE, mode)
        out.append(rec)
        import gc
        gc.collect()
    elapsed = round(time.time() - t0, 1)
    summary = {}
    for mode in modes:
        ok = int(sum(bool((r.get(mode) or {}).get('quality_ok')) for r in out))
        summary[mode] = dict(
            measured=len(out),
            quality_ok=ok,
            incoming_ghost=_ghosts(out, mode),
            reasons=dict(Counter(
                x for r in out for x in ((r.get(mode) or {}).get('quality_reasons') or [])
            )),
        )
    return dict(elapsed_s=elapsed, summary=summary, rows=out)


def main():
    os.environ.setdefault('DECK_SEP', 'ls')
    dest_stab = os.path.join(HERE, 'deck_sep_adaptive_1129d.json')
    dest_qual = os.path.join(HERE, 'deck_sep_quality_local_1129d.json')

    print('=== 19-pair 24s vs 60s ===', flush=True)
    report = B.run_19()
    json.dump(report, open(dest_stab, 'w'), indent=1)
    print(json.dumps(report['summary'], indent=2), flush=True)
    print('wrote', dest_stab, flush=True)

    prev = json.load(open(os.path.join(HERE, 'deck_sep_quality_1016.json')))
    accs = B.load_accepted()
    local_ids = []
    for r in prev['rows']:
        acc = accs.get(r['id'])
        if not acc:
            continue
        v = acc.get('video_id')
        mix = os.path.join(B.WORK, 'mixes', f'{v}.m4a') if v else None
        sa, sb = B.find_src(acc['a']['yt']), B.find_src(acc['b']['yt'])
        if mix and os.path.exists(mix) and sa and sb:
            local_ids.append(r['id'])
    n_all = prev['summary']['n']
    print(f'=== local quality on {len(local_ids)} of {n_all} rows ===', flush=True)
    qual = run_quality_ids(local_ids)
    old = {r['id']: r for r in prev['rows'] if not r.get('error')}
    prior = dict(ls_ok=0, adaptive_ok=0, ls_ghost=0, adaptive_ghost=0, n=0)
    for rid in local_ids:
        r = old.get(rid)
        if not r:
            continue
        prior['n'] += 1
        if r['ls'].get('quality_ok'):
            prior['ls_ok'] += 1
        if r['adaptive'].get('quality_ok'):
            prior['adaptive_ok'] += 1
        if any('incoming ghost' in x for x in (r['ls'].get('quality_reasons') or [])):
            prior['ls_ghost'] += 1
        if any('incoming ghost' in x for x in (r['adaptive'].get('quality_reasons') or [])):
            prior['adaptive_ghost'] += 1
    qual['prior_1016_on_same_ids'] = prior
    qual['ids'] = local_ids
    json.dump(qual, open(dest_qual, 'w'), indent=1)
    print(json.dumps(qual['summary'], indent=2), flush=True)
    print('prior_1016_on_same_ids', prior, flush=True)
    print('wrote', dest_qual, flush=True)


if __name__ == '__main__':
    main()

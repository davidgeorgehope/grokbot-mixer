#!/usr/bin/env python3
"""Rebuild voc_overlap_pro from a versioned adaptive deck_levels overlay.

Does not overwrite protrans/results/voc_overlap_pro.json. Uses the same
Demucs stems in /workspace/scratch/v1pro as analyze_pro.py.
"""
from __future__ import annotations
import json, os, sys, glob, math
import numpy as np

ROOT = '/workspace/mixes'
sys.path.insert(0, f'{ROOT}/protrans')
sys.path.insert(0, f'{ROOT}/protrans/voc_overlap')
import analyze_pro as A
import pro_exclusions as EX

def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--overlay', required=True, help='dir of per-id JSON with deck_levels')
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    ex = EX.excluded_ids(force=True)
    fids, skipped, missing_dl = [], [], []
    for pa in sorted(glob.glob(f'{A.W}/*_a.json')):
        fid = os.path.basename(pa)[:-7]
        if not os.path.exists(f'{A.W}/{fid}_b.json'):
            continue
        if fid in ex:
            skipped.append(dict(id=fid, reason=EX.reasons().get(fid)))
            continue
        op = os.path.join(args.overlay, fid + '.json')
        if not os.path.exists(op):
            missing_dl.append(fid)
            continue
        ov = json.load(open(op))
        if not ov.get('deck_levels') or ov.get('error'):
            missing_dl.append(fid)
            continue
        feat_path = f'{A.FEAT}/{fid}.json'
        if not os.path.exists(feat_path):
            missing_dl.append(fid)
            continue
        # Patch a temp in-memory feature by writing a sidecar the one() loader can see.
        # analyze_pro.one reads FEAT/{id}.json. We temporarily swap deck_levels via a
        # monkeypatch of json.load... simpler: copy feat, replace deck_levels in a
        # shadow dir, and point A.FEAT at it.
        fids.append((fid, ov['deck_levels']))

    shadow = os.path.join(os.path.dirname(args.out), '_voc_shadow_features')
    os.makedirs(shadow, exist_ok=True)
    use = []
    for fid, dl in fids:
        src = json.load(open(f'{A.FEAT}/{fid}.json'))
        src['deck_levels'] = dl
        # Prefer adaptive overlap / rise_tail when present in the overlay
        ov = json.load(open(os.path.join(args.overlay, fid + '.json')))
        if ov.get('overlap_bars') is not None:
            src['overlap_bars'] = ov['overlap_bars']
        json.dump(src, open(os.path.join(shadow, fid + '.json'), 'w'))
        use.append(fid)
    old = A.FEAT
    A.FEAT = shadow
    try:
        rows = [A.one(fid) for fid in use]
    finally:
        A.FEAT = old

    from collections import Counter
    classes = Counter(r['bclass'] for r in rows)
    n = len(rows)
    rates = {k: round(v / n, 4) for k, v in classes.items()} if n else {}
    pmax = max(rates.values()) if rates else 1

    def pct(xs, p):
        xs = [x for x in xs if x is not None]
        return None if not xs else float(np.percentile(xs, p))

    def dist(key, pred=None):
        xs = [r[key] for r in rows if pred is None or pred(r)]
        xs = [x for x in xs if x is not None]
        if not xs:
            return {}
        return dict(n=len(xs), mean=round(float(np.mean(xs)), 3),
                    p50=round(pct(xs, 50), 3), p75=round(pct(xs, 75), 3),
                    p90=round(pct(xs, 90), 3), p95=round(pct(xs, 95), 3),
                    max=round(float(max(xs)), 3))

    overlap = [r for r in rows if r['v1_bars'] > 0]
    v1_sum = sum(r['v1_bars'] for r in rows) or 1
    out = dict(
        n=n, skipped_excluded=skipped, missing_overlay=missing_dl,
        note='Versioned voc-overlap table from DECK_SEP=adaptive deck_levels overlay. '
             'Does not overwrite protrans/results/voc_overlap_pro.json. '
             'Limited to blends that already have Demucs stems in /workspace/scratch/v1pro.',
        class_counts=dict(classes), class_rates=rates,
        class_nats={k: round(-math.log(max(p, 1e-3) / pmax), 4) for k, p in rates.items()},
        v1_bars=dist('v1_bars'),
        v1_bars_when_overlap=dist('v1_bars', lambda r: r['v1_bars'] > 0),
        both_lead_bars=dist('both_lead_bars'),
        ducked_bars=dist('ducked_bars'),
        xor_frac_when_overlap=dist('xor_frac', lambda r: r['v1_bars'] > 0),
        n_with_v1=len(overlap), n_without_v1=n - len(overlap),
        fail_rate_any_v1=round(len(overlap) / n, 3) if n else None,
        fail_rate_both_lead_ge4=round(sum(r['both_lead_bars'] >= 4 for r in rows) / n, 3) if n else None,
        share_of_v1_bars=dict(
            both_lead=round(sum(r['both_lead_bars'] for r in rows) / v1_sum, 3),
            lead_backing=round(sum(r['lead_backing_bars'] for r in rows) / v1_sum, 3),
            both_present=round(sum(r['both_present_bars'] for r in rows) / v1_sum, 3),
        ),
        rows=rows,
    )
    json.dump(out, open(args.out, 'w'), indent=1)
    show = {k: out[k] for k in out if k != 'rows'}
    print(json.dumps(show, indent=2))
    print('wrote', args.out)
    # shadow features are derived and rebuildable; drop them
    import shutil
    shutil.rmtree(shadow, ignore_errors=True)

if __name__ == '__main__':
    main()

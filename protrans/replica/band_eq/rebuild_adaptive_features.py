#!/usr/bin/env python3
"""Rebuild adaptive-deck-sep feature tables (issue #27) into a versioned output dir.

Re-fits DECK_SEP=adaptive deck_levels for every measurable corpus_v2 row,
then measures EQ / fader quality, knobs, rise_tail, overlap_bars, and
bass_swap_bar. Does not overwrite corpus_v2/features or production packs.

Scratch tree (same layout as the 824-row quality recount):
  $DECKSEP_ROOT/code/     this pack
  $DECKSEP_ROOT/audio/    Drive clips + sources
  $DECKSEP_ROOT/results/  versioned outputs
"""
from __future__ import annotations

import gc
import json
import os
import sys
import time
import traceback
from collections import Counter

ROOT = os.environ.get('DECKSEP_ROOT') or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CODE = os.path.join(ROOT, 'code')
AUDIO = os.path.join(ROOT, 'audio')
RESULTS = os.environ.get('ADAPTIVE_FEAT_OUT') or os.path.join(ROOT, 'results')
os.makedirs(RESULTS, exist_ok=True)
DL_DIR = os.path.join(RESULTS, 'deck_levels')
os.makedirs(DL_DIR, exist_ok=True)

for p in (os.path.join(CODE, 'src2'), os.path.join(CODE, 'protrans'),
          os.path.join(CODE, 'src', 'eval')):
    if os.path.isdir(p) and p not in sys.path:
        sys.path.insert(0, p)
# Also work when run from the box checkout (no pack).
for p in ('/workspace/mixes/src2', '/workspace/mixes/protrans',
          '/workspace/mixes/src/eval'):
    if os.path.isdir(p) and p not in sys.path:
        sys.path.insert(0, p)

import numpy as np
import deck_sep as S
import band_eq as B
import real_blend
import diagnose_gap as D
import corpus_v2_pipeline as CP

MODE = 'adaptive'


def jsonable(x):
    if isinstance(x, dict):
        return {k: jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [jsonable(v) for v in x]
    if isinstance(x, (np.floating, np.integer)):
        return x.item()
    if isinstance(x, np.ndarray):
        return x.tolist()
    if isinstance(x, (np.bool_, bool)):
        return bool(x)
    if x is None or isinstance(x, (str, int, float)):
        return x
    return str(x)


def slim_levels(lv):
    if not lv:
        return None
    skip = {'rel', 'ref'}
    out = {}
    for k, v in lv.items():
        if k in skip:
            continue
        if isinstance(v, (list, np.ndarray)) and len(v) > 40:
            continue
        out[k] = v
    return out


def measure_from_dl(dl, blend=None):
    q = B.quality(dl) if dl else dict(ok=False, observed=False, reasons=['no_deck_levels'])
    h = B.handoffs(dl) if dl else None
    lv = slim_levels(B.measure_levels(dl) if dl else None)
    kn = None
    try:
        kn = B.measure_knobs(dl) if dl else None
        if kn and 'q' in kn:
            kn = dict(kn)
    except Exception as e:
        kn = dict(error=str(e)[-200:])
    rec = dict(quality=q, handoffs=h, levels=lv, knobs=kn)
    if dl and dl.get('residual_frac'):
        rec['residual_p50'] = round(float(np.median(dl['residual_frac'])), 4)
        rec['fit_confidence_p50'] = round(float(np.median(dl.get('fit_confidence') or [0])), 4)
    if blend:
        rec['overlap_bars'] = blend.get('overlap_bars')
        rec['bass_swap_bar'] = blend.get('bass_swap_bar')
        rec['rise_tail'] = blend.get('gains')
        rec['flagged'] = bool(blend.get('flagged'))
        rec['deck_sep'] = blend.get('deck_sep')
    return rec


def measure_row(row):
    clip = os.path.join(AUDIO, row['clip_rel'])
    sa = os.path.join(AUDIO, row['sa_rel'])
    sb = os.path.join(AUDIO, row['sb_rel'])
    missing = [p for p in (clip, sa, sb) if not os.path.exists(p)]
    if missing:
        return dict(id=row['id'], error='missing_audio',
                    missing=[os.path.relpath(p, AUDIO) for p in missing],
                    old_ok=row.get('old_ok'))
    mix, aligned, locs = S.align_paths(clip, sa, sb)
    if aligned is None:
        return dict(id=row['id'], error='source_locator_failed', old_ok=row.get('old_ok'),
                    locs=[{k: loc.get(k) for k in ('z', 'cc', 'mix_t', 'track_t', 'refine_lag', 'mixin')}
                          for loc in (locs or [])])
    try:
        gains, rec, times, hop, meta = S.fit_gains(mix, aligned[0], aligned[1], mode_name=MODE)
        blend = real_blend.assess(gains['all']['a'], gains['all']['b'], hop / D.SR, D.BAR_SEC)
        blend['gains'] = CP._curve_summary(gains, times, hop, D)
        blend['deck_sep'] = dict(
            mode=meta['mode'],
            locate=[{k: loc.get(k) for k in ('z', 'cc', 'mix_t', 'track_t', 'refine_lag', 'mixin')}
                    for loc in locs],
        )
        try:
            swap = CP.bass_swap_bar_from_gains(gains, hop, D)
            blend['bass_swap_bar'] = None if swap is None else round(float(swap), 2)
        except Exception:
            blend['bass_swap_bar'] = None
        dl = S.deck_levels_from_gains(gains, hop, residual=meta.get('residual'))
        out = dict(id=row['id'], old_ok=row.get('old_ok'), mode=MODE, deck_levels=dl)
        out.update(measure_from_dl(dl, blend))
        return out
    finally:
        del mix, aligned


def write_row(rec):
    fid = rec['id']
    path = os.path.join(DL_DIR, fid + '.json')
    tmp = path + '.tmp'
    json.dump(jsonable(rec), open(tmp, 'w'))
    os.replace(tmp, path)


def summarise(rows):
    measured = [r for r in rows if r.get('deck_levels') and not r.get('error')]
    skipped = [r for r in rows if r.get('error')]
    qok = [r for r in measured if (r.get('quality') or {}).get('ok')]
    reasons = Counter()
    for r in measured:
        for x in ((r.get('quality') or {}).get('reasons') or []):
            reasons[x] += 1
    ghosts = sum(1 for r in measured if any('incoming ghost' in x for x in ((r.get('quality') or {}).get('reasons') or [])))
    return dict(
        n=len(rows), measured=len(measured), skipped=len(skipped),
        quality_ok=len(qok),
        incoming_ghost=ghosts,
        overlap_measured=sum(1 for r in measured if r.get('overlap_bars') is not None),
        bass_swap_measured=sum(1 for r in measured if r.get('bass_swap_bar') is not None or ((r.get('handoffs') or {}).get('bass_swap') is not None)),
        quality_reasons=dict(reasons),
        errors=dict(Counter(r.get('error') for r in skipped)),
    )


def load_progress():
    prog_path = os.path.join(RESULTS, 'progress.jsonl')
    done = {}
    if os.path.exists(prog_path):
        with open(prog_path) as f:
            for line in f:
                if line.strip():
                    r = json.loads(line)
                    done[r['id']] = r
    # also resume from already-written deck_levels files
    if os.path.isdir(DL_DIR):
        for name in os.listdir(DL_DIR):
            if name.endswith('.json'):
                fid = name[:-5]
                if fid not in done:
                    try:
                        rec = json.load(open(os.path.join(DL_DIR, name)))
                        done[fid] = {k: rec[k] for k in rec if k != 'deck_levels'}
                        done[fid]['id'] = fid
                        done[fid]['_has_dl'] = bool(rec.get('deck_levels'))
                    except Exception:
                        pass
    return done, prog_path


def compare_stored(rows, stored_path):
    if not os.path.exists(stored_path):
        return dict(error='no stored_slim')
    stored = json.load(open(stored_path))
    src = stored.get('rows') or stored
    both = []
    for r in rows:
        if r.get('error') or not r.get('quality'):
            continue
        s = src.get(r['id'])
        if not s or not s.get('quality'):
            continue
        aq, sq = r['quality'], s['quality']
        ah, sh = r.get('handoffs') or {}, s.get('handoffs') or {}
        rec = dict(
            id=r['id'], keep=s.get('keep'),
            stored_ok=bool(sq.get('ok')), adaptive_ok=bool(aq.get('ok')),
            stored_reasons=sq.get('reasons') or [],
            adaptive_reasons=aq.get('reasons') or [],
        )
        diffs = {}
        for key in ('fader_cross', 'bass_swap', 'mids_swap', 'highs_swap'):
            a, b = ah.get(key), sh.get(key)
            if a is not None and b is not None:
                diffs[key] = round(float(a) - float(b), 3)
        rec['handoff_diff'] = diffs
        both.append(rec)

    def ok(flag):
        return int(sum(1 for r in both if r[flag]))

    def absdiff(key):
        xs = [abs(r['handoff_diff'][key]) for r in both if key in r['handoff_diff']]
        if not xs:
            return {}
        return dict(n=len(xs), mean=round(float(np.mean(xs)), 3),
                    p50=round(float(np.median(xs)), 3),
                    p90=round(float(np.percentile(xs, 90)), 3),
                    max=round(float(max(xs)), 3),
                    within_2=int(sum(x <= 2 for x in xs)))

    keep = [r for r in both if r.get('keep')]
    return dict(
        n_compared=len(both), n_compared_kept=len(keep),
        stored_ok=ok('stored_ok'), adaptive_ok=ok('adaptive_ok'),
        both_ok=int(sum(1 for r in both if r['stored_ok'] and r['adaptive_ok'])),
        only_stored=int(sum(1 for r in both if r['stored_ok'] and not r['adaptive_ok'])),
        only_adaptive=int(sum(1 for r in both if r['adaptive_ok'] and not r['stored_ok'])),
        neither=int(sum(1 for r in both if not r['stored_ok'] and not r['adaptive_ok'])),
        handoff_abs_diff={k: absdiff(k) for k in ('fader_cross', 'bass_swap', 'mids_swap', 'highs_swap')},
        kept=dict(
            n=len(keep),
            stored_ok=int(sum(1 for r in keep if r['stored_ok'])),
            adaptive_ok=int(sum(1 for r in keep if r['adaptive_ok'])),
            both_ok=int(sum(1 for r in keep if r['stored_ok'] and r['adaptive_ok'])),
            only_stored=int(sum(1 for r in keep if r['stored_ok'] and not r['adaptive_ok'])),
            only_adaptive=int(sum(1 for r in keep if r['adaptive_ok'] and not r['stored_ok'])),
        ),
    )


def build_band_eq_table(rows, accepted_path, excluded):
    acc = {}
    if os.path.exists(accepted_path):
        for line in open(accepted_path):
            rec = json.loads(line)
            acc[rec['id']] = rec
    measured = []
    skipped = []
    for r in rows:
        rec = acc.get(r['id']) or dict(id=r['id'])
        if rec and not B.keep_id(rec, excluded):
            skipped.append(dict(id=r['id'], dj=rec.get('dj'), reason='excluded'))
            continue
        if r.get('error') or not r.get('quality'):
            skipped.append(dict(id=r['id'], dj=rec.get('dj'), reason=r.get('error') or 'no_quality'))
            continue
        row = dict(id=r['id'], dj=rec.get('dj'), mix_id=rec.get('mix_id'),
                   ok=bool((r.get('levels') or {}) or (r.get('quality') or {}).get('ok')),
                   has_deck_levels=True,
                   quality=r.get('quality'), handoffs=r.get('handoffs'),
                   residual_p50=r.get('residual_p50'),
                   overlap_bars=r.get('overlap_bars'),
                   bass_swap_bar=r.get('bass_swap_bar'))
        if r.get('levels'):
            row.update(r['levels'])
        if r.get('knobs') and not (isinstance(r['knobs'], dict) and r['knobs'].get('error')):
            row['knobs'] = r['knobs']
        measured.append(row)
    # summarize numeric fields the same way measure_pro does, when possible
    try:
        summ = B.summarize(measured)
    except Exception as e:
        summ = dict(error=str(e)[-200:], n=len(measured),
                    quality_ok=int(sum(1 for r in measured if (r.get('quality') or {}).get('ok'))))
    return dict(
        note='Versioned BAND_EQ / fader measurements from DECK_SEP=adaptive deck_levels. '
             'Not a production pack. Kept corpus_v2 rows only (MC-dip / quarantined / unscanned excluded).',
        mode=MODE, n_measured=len(measured), n_skipped=len(skipped),
        quality_ok=int(sum(1 for r in measured if (r.get('quality') or {}).get('ok'))),
        summary=summ, skipped=skipped, rows=measured,
    )


def main():
    os.environ.setdefault('DECK_SEP', MODE)
    man_path = os.path.join(CODE, 'manifest.json')
    if not os.path.exists(man_path):
        man_path = os.path.join(CODE, 'protrans', 'replica', 'band_eq', 'manifest_1016.json')
    manifest = json.load(open(man_path))
    rows_in = manifest['rows'] if isinstance(manifest, dict) and 'rows' in manifest else manifest
    stored_path = os.path.join(CODE, 'stored_slim.json')
    if not os.path.exists(stored_path):
        stored_path = os.path.join(RESULTS, 'stored_slim.json')
    accepted_path = os.path.join(CODE, 'accepted.jsonl')
    if not os.path.exists(accepted_path):
        accepted_path = os.path.join(CODE, 'protrans', 'corpus_v2', 'accepted.jsonl')
    excl_path = os.path.join(CODE, 'mc_excluded.json')
    excluded = set()
    if os.path.exists(excl_path):
        j = json.load(open(excl_path))
        excluded = set((j.get('ids') or {}).keys())
    else:
        try:
            import pro_exclusions as EX
            excluded = EX.excluded_ids(force=True)
        except Exception:
            excluded = set()

    done, prog_path = load_progress()
    print(f'rebuild adaptive features: resume {len(done)} already done of {len(rows_in)}; mode={MODE}', flush=True)
    t0 = time.time()
    n_new = 0
    with open(prog_path, 'a') as pf:
        for i, row in enumerate(rows_in, 1):
            if row['id'] in done:
                continue
            t1 = time.time()
            try:
                rec = measure_row(row)
            except Exception as e:
                rec = dict(id=row['id'], error='exception', detail=str(e)[-240:],
                           old_ok=row.get('old_ok'), traceback=traceback.format_exc()[-800:])
            rec['sec'] = round(time.time() - t1, 2)
            write_row(rec)
            slim = {k: rec[k] for k in rec if k != 'deck_levels'}
            done[row['id']] = slim
            done[row['id']]['_has_dl'] = bool(rec.get('deck_levels'))
            pf.write(json.dumps(jsonable(slim)) + '\n')
            pf.flush()
            n_new += 1
            if n_new == 1 or n_new % 10 == 0 or i == len(rows_in):
                rows = [done[r['id']] for r in rows_in if r['id'] in done]
                s = summarise(rows)
                s['elapsed_s'] = round(time.time() - t0, 1)
                s['last_id'] = row['id']
                s['last_sec'] = rec.get('sec')
                print(json.dumps(s), flush=True)
            gc.collect()

    # Reload full rows (with deck_levels) for the tables
    full = []
    for r in rows_in:
        path = os.path.join(DL_DIR, r['id'] + '.json')
        if os.path.exists(path):
            full.append(json.load(open(path)))
        elif r['id'] in done:
            full.append(done[r['id']])
    summary = summarise(full)
    summary['elapsed_s'] = round(time.time() - t0, 1)
    compare = compare_stored(full, stored_path)
    table = build_band_eq_table(full, accepted_path, excluded)
    report = dict(
        note='Versioned adaptive deck-sep feature rebuild (issue #27). '
             'Does not overwrite corpus_v2/features or production BAND_EQ packs. '
             'Rollback for the live separator remains DECK_SEP=ls or DECK_SEP_OFF=1.',
        mode=MODE,
        residual_gate=getattr(S, 'RESIDUAL_GATE', None),
        gate_hold_s=getattr(S, 'GATE_HOLD_S', None),
        locate='overlap+local_refine',
        summary=summary,
        compare_stored=compare,
        band_eq_quality_ok=table.get('quality_ok'),
        band_eq_n=table.get('n_measured'),
    )
    json.dump(jsonable(report), open(os.path.join(RESULTS, 'summary.json'), 'w'), indent=1)
    json.dump(jsonable(compare), open(os.path.join(RESULTS, 'compare_stored.json'), 'w'), indent=1)
    json.dump(jsonable(table), open(os.path.join(RESULTS, 'band_eq_pro.json'), 'w'), indent=1)
    print('WROTE', RESULTS, json.dumps(jsonable(report['summary'])), flush=True)
    print('COMPARE', json.dumps(jsonable(compare)), flush=True)
    return 0 if summary.get('measured', 0) > 0 else 2


if __name__ == '__main__':
    raise SystemExit(main())

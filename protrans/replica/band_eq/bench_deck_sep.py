#!/usr/bin/env python3
"""24 s vs 60 s deck-separation stability (issue #27).

Re-runs the same 19 pro blends from wide_window.json with the original
global-lag NNLS, piecewise-lag NNLS, and adaptive STFT Wiener. Reports
handoff positions relative to the listed mix-in, quality-gate survival,
and (optional) the 1,016-row quality corpus when sources are on disk.

Does not use the mix render slot. Processes one blend at a time.
"""
from __future__ import annotations

import gc
import json
import os
import sys
import tempfile
import time
import subprocess

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, '/workspace/mixes/src2')
sys.path.insert(0, '/workspace/mixes/protrans')
import band_eq as B
import deck_sep as S

WORK = '/workspace/mixes/protrans/corpus_v2/work'
POST = 40.0
NARROW_PRE, WIDE_PRE = 24.0, 60.0
MODES = ('ls', 'lag_nnls', 'adaptive')
SRC_DIRS = (
    '/workspace/mixes/src2',
    '/workspace/mixes/src2_pin_n1121',
    '/workspace/mixes/protrans/lib',
    f'{WORK}/lib',
    '/workspace/mixes/protrans/corpus_v2/feat_lib',
    '/tmp/deck_sep_src',
)


def find_src(yt):
    for d in SRC_DIRS:
        for ext in ('.m4a', '.wav', '.flac', '.mp3'):
            p = os.path.join(d, yt + ext)
            if os.path.exists(p):
                return p
    return None


def load_accepted():
    rows = {}
    with open('/workspace/mixes/protrans/corpus_v2/accepted.jsonl') as f:
        for line in f:
            r = json.loads(line)
            rows[r['id']] = r
    return rows


def cut_clip(mix_path, t0, dur, dest):
    subprocess.run(
        ['ffmpeg', '-v', 'error', '-y', '-ss', f'{t0:.3f}', '-t', f'{dur:.3f}',
         '-i', mix_path, '-ac', '1', '-ar', '22050', dest],
        check=True, capture_output=True,
    )


def rel_handoffs(dl, pre):
    h = B.handoffs(dl) or {}
    out = {}
    for key in ('fader_cross', 'bass_swap', 'mids_swap', 'highs_swap'):
        v = h.get(key)
        out[key] = None if v is None else round(float(v - pre / dl['bar_sec']), 2)
    q = B.quality(dl)
    out['quality_ok'] = bool(q.get('ok'))
    out['quality_reasons'] = q.get('reasons') or []
    if dl.get('residual_frac'):
        out['residual_p50'] = round(float(np.median(dl['residual_frac'])), 4)
    return out, h


def measure_width(acc, pre, modes):
    """Align once, then fit every mode on the same placed sources."""
    import real_blend
    import diagnose_gap as D
    import corpus_v2_pipeline as CP
    v = acc['video_id']
    mixp = os.path.join(WORK, 'mixes', f'{v}.m4a')
    sa, sb = find_src(acc['a']['yt']), find_src(acc['b']['yt'])
    pre_s = float(acc['t_b']) - max(0.0, float(acc['t_b']) - pre)
    if not (os.path.exists(mixp) and sa and sb):
        return {m: dict(error='missing_audio', pre_s=pre_s) for m in modes}
    t0 = max(0.0, float(acc['t_b']) - pre)
    dur = float(acc['t_b']) - t0 + POST
    out = {}
    with tempfile.TemporaryDirectory() as td:
        clip = os.path.join(td, 'clip.wav')
        cut_clip(mixp, t0, dur, clip)
        mix, aligned, locs = S.align_paths(clip, sa, sb)
        if aligned is None:
            return {m: dict(error='source_locator_failed', pre_s=pre_s) for m in modes}
        for mode in modes:
            try:
                gains, rec, times, hop, meta = S.fit_gains(mix, aligned[0], aligned[1], mode_name=mode)
                r = real_blend.assess(gains['all']['a'], gains['all']['b'], hop / D.SR, D.BAR_SEC)
                dl = S.deck_levels_from_gains(gains, hop, residual=meta.get('residual'))
            except Exception as e:
                out[mode] = dict(error=str(e)[-200:], pre_s=pre_s)
                continue
            if not dl:
                out[mode] = dict(error='no_deck_levels', pre_s=pre_s, flagged=r.get('flagged'))
                continue
            rel, _ = rel_handoffs(dl, pre_s)
            rel['pre_s'] = pre_s
            rel['flagged'] = bool(r.get('flagged'))
            rel['n_bars'] = dl.get('n_bars')
            out[mode] = rel
        del mix, aligned
    return out


def measure_pair(acc, pre, mode):
    return measure_width(acc, pre, (mode,))[mode]


def summarise(rows, mode):

    keys = ('fader_cross', 'bass_swap', 'mids_swap', 'highs_swap')
    out = {}
    for key in keys:
        both = []
        cens = 0
        for r in rows:
            n, w = (r['narrow'].get(key), r['wide'].get(key))
            if n is None or w is None:
                if (n is None) != (w is None):
                    cens += 1
                continue
            both.append(abs(n - w))
        out[key] = dict(
            both_measured=len(both),
            within_2_bars=int(sum(x <= 2 for x in both)),
            median_abs_diff=None if not both else round(float(np.median(both)), 3),
            max_abs_diff=None if not both else round(float(max(both)), 3),
            censored_in_one_only=cens,
            censored_in_both=int(sum(r['narrow'].get(key) is None and r['wide'].get(key) is None for r in rows)),
        )
    out['quality'] = dict(
        narrow_ok=int(sum(bool(r['narrow'].get('quality_ok')) for r in rows)),
        wide_ok=int(sum(bool(r['wide'].get('quality_ok')) for r in rows)),
        both_ok=int(sum(bool(r['narrow'].get('quality_ok') and r['wide'].get('quality_ok')) for r in rows)),
        n=len(rows),
    )
    return out


def run_19(modes=MODES):
    accs = load_accepted()
    wide = json.load(open(os.path.join(HERE, 'wide_window.json')))
    wide = wide['rows'] if isinstance(wide, dict) else wide
    results = {m: [] for m in modes}
    t0 = time.time()
    for i, wr in enumerate(wide, 1):
        acc = accs[wr['id']]
        print(f'[{i}/{len(wide)}] {wr["id"]}', flush=True)
        t1 = time.time()
        narrows = measure_width(acc, NARROW_PRE, modes)
        gc.collect()
        wides = measure_width(acc, WIDE_PRE, modes)
        gc.collect()
        elapsed = round(time.time() - t1, 1)
        for mode in modes:
            narrow, wide_m = narrows[mode], wides[mode]
            row = dict(id=wr['id'], dj=wr.get('dj') or acc.get('dj'),
                       group='zero' if wr.get('narrow_swap') == 0 else 'control',
                       narrow=narrow, wide=wide_m, sec=elapsed)
            results[mode].append(row)
            def fmt(d, k):
                return d.get(k) if not d.get('error') else f"err:{d['error']}"
            print('  ', mode,
                  'fader', (fmt(narrow, 'fader_cross'), fmt(wide_m, 'fader_cross')),
                  'bass', (fmt(narrow, 'bass_swap'), fmt(wide_m, 'bass_swap')),
                  'q', narrow.get('quality_ok'), wide_m.get('quality_ok'),
                  flush=True)
        print(f'  elapsed {elapsed}s', flush=True)
    summary = {m: summarise(results[m], m) for m in modes}
    return dict(n=len(wide), elapsed_s=round(time.time() - t0, 1),
                modes=list(modes), summary=summary, rows=results)


def run_quality_corpus(mode='adaptive', limit=None):
    """Re-measure quality() on corpus feature clips' source audio, 24 s path."""
    accs = load_accepted()
    qv = json.load(open(os.path.join(HERE, 'quality_v3.json')))
    corpus = qv['corpus']
    if limit:
        corpus = corpus[:int(limit)]
    out = []
    skipped = 0
    for i, row in enumerate(corpus, 1):
        acc = accs.get(row['id'])
        if not acc:
            skipped += 1
            continue
        v = acc.get('video_id')
        mix = os.path.join(WORK, 'mixes', f'{v}.m4a') if v else None
        sa, sb = find_src(acc['a']['yt']), find_src(acc['b']['yt'])
        if not (mix and os.path.exists(mix) and sa and sb):
            skipped += 1
            continue
        rec = measure_pair(acc, NARROW_PRE, mode)
        rec['id'] = row['id']
        rec['old_ok'] = bool(row.get('ok'))
        out.append(rec)
        if i % 10 == 0:
            ok = sum(1 for r in out if r.get('quality_ok'))
            print(f'  quality {mode}: {len(out)} measured, {ok} ok, {skipped} skipped', flush=True)
        gc.collect()
    return dict(measured=len(out), skipped=skipped,
                ok=int(sum(1 for r in out if r.get('quality_ok'))),
                old_ok_among_measured=int(sum(1 for r in out if r.get('old_ok'))),
                rows=out)


def main():
    os.environ.setdefault('DECK_SEP', 'ls')  # bench calls modes explicitly
    dest = os.path.join(HERE, 'deck_sep_adaptive_1129.json')
    report = run_19()
    if os.environ.get('DECK_SEP_QUALITY'):
        for mode in MODES:
            print('quality corpus', mode, flush=True)
            report.setdefault('corpus_quality', {})[mode] = run_quality_corpus(
                mode, limit=os.environ.get('DECK_SEP_QUALITY_LIMIT'))
    json.dump(report, open(dest, 'w'), indent=1)
    print(json.dumps(report['summary'], indent=2))
    print('wrote', dest)


if __name__ == '__main__':
    main()

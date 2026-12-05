#!/usr/bin/env python3
"""Daily blind clips: pro + default engine + JOINT_PICKER=1 engine for one protrans pick (2026-11-28).

Renders both engines blind from the two source tracks with rules.json (JOINT_PICKER only on the joint arm, pack
replica/joint_pack), scores each against the pro clip, measures whether the two engine renders differ across the blend
(render_joint_ab.hop_diff on 0.1 s hops, plus 1 s band-diff spans), and writes 40 s clips, each starting 10 s before its
own blend start with a short tick there, loudness-matched to -14 LUFS. Each engine render is cropped with enough audio
after the blend (BB_MIN_AFTER_BLEND_S) so the 40 s window is covered even when the joint window is short (8 bars vs
the default 16). cut() refuses to pad a short render with silence. A hard pre-ship check then fails if any clip has
trailing or internal digital silence over 0.5 s, or is shorter than the source slice. Near-identical engines -> 2 clips
(pro + ours), else 3 clips A/B/C in random order. Key goes to /workspace/private only.
usage: python3 protrans/daily_export.py <pick_id> <date> <pro_blend_start_s_in_pro_clip>"""
import copy, json, os, random, sys, tempfile, subprocess
import numpy as np, soundfile as sf
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H); sys.path.insert(0, os.path.join(H, 'replica'))
import paths, recreate, score, cleanup, render_planner_clips as RP
import run_admitted_tune as T
from render_joint_ab import hop_diff

PRE, DUR = 10.0, 40.0
CLIP_MARGIN_S = 1.0  # don't land on the last sample after rounding / mp3 encoder delay
SILENCE_DB, SILENCE_MAX_S = -50.0, 0.5  # digital pad; same threshold as silencedetect on the 2026-12-05 B fault


def require_clip_span(pre=PRE, dur=DUR, margin_s=CLIP_MARGIN_S):
    """Ask blend_bench.render to crop enough audio for a listen clip of dur seconds starting pre seconds before the blend."""
    os.environ['BB_MIN_BEFORE_BLEND_S'] = str(float(pre))
    os.environ['BB_MIN_AFTER_BLEND_S'] = str(float(dur) - float(pre) + float(margin_s))


def blend_s_of(info, M):
    """Seconds from the start of the rendered snippet to the blend. Default crop is 8 bars of pre-roll."""
    sn = info.get('snip') or {}
    bar = RP._bar_sec(M)
    if sn.get('start') is not None and sn.get('s0') is not None:
        return (int(sn['start']) - int(sn['s0'])) * bar
    return 8 * bar


def silence_runs(y, sr, thresh_db=SILENCE_DB, min_s=SILENCE_MAX_S):
    """Runs of (start_s, end_s, dur_s) where abs peak stays below thresh_db for at least min_s."""
    y = np.asarray(y)
    amp = np.max(np.abs(y), axis=1) if y.ndim == 2 else np.abs(y)
    thr = 10 ** (float(thresh_db) / 20.0)
    quiet = np.asarray(amp) < thr
    runs, i, n = [], 0, len(quiet)
    while i < n:
        if not quiet[i]:
            i += 1
            continue
        j = i + 1
        while j < n and quiet[j]:
            j += 1
        dur = (j - i) / float(sr)
        if dur >= min_s - 1e-9:
            runs.append((i / float(sr), j / float(sr), dur))
        i = j
    return runs


def check_shippable(y, sr, *, source_n=None, label='clip', thresh_db=SILENCE_DB, max_s=SILENCE_MAX_S):
    """Fail loudly (no fallback) if the clip is shorter than its source slice or has digital silence over max_s."""
    y = np.asarray(y)
    if source_n is not None and len(y) < int(source_n):
        raise RuntimeError(
            f'{label}: clip has {len(y)} samples ({len(y) / float(sr):.3f}s), '
            f'shorter than its source slice ({int(source_n)} samples, {int(source_n) / float(sr):.3f}s). '
            f'Refusing to ship.')
    runs = silence_runs(y, sr, thresh_db=thresh_db, min_s=max_s)
    if runs:
        bits = ', '.join(f'{a:.2f}-{b:.2f}s ({d:.2f}s)' for a, b, d in runs)
        raise RuntimeError(
            f'{label}: digital silence over {max_s}s at {bits} (threshold {thresh_db} dB). '
            f'Refusing to ship.')
    return y


def check_shippable_file(path, *, source_n=None, label=None, thresh_db=SILENCE_DB, max_s=SILENCE_MAX_S):
    """Load a wav/mp3 and run check_shippable. Temporary decode only; no padding."""
    import soundfile as sf
    label = label or os.path.basename(path)
    try:
        y, sr = sf.read(path)
    except Exception:
        tmp = tempfile.NamedTemporaryFile(suffix='.wav', delete=False)
        tmp.close()
        try:
            subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', path, tmp.name], check=True)
            y, sr = sf.read(tmp.name)
        finally:
            try:
                os.remove(tmp.name)
            except OSError:
                pass
    return check_shippable(y, sr, source_n=source_n, label=label, thresh_db=thresh_db, max_s=max_s)



def arm(rec, rules, tag):
    require_clip_span()
    sa = os.path.join(paths.LIB, rec['a']['yt'] + '.m4a'); sb = os.path.join(paths.LIB, rec['b']['yt'] + '.m4a')
    info = recreate.recreate(rec['a']['yt'], rec['b']['yt'], sa, sb,
                             hint_a_played_sec=(rec.get('window') or {}).get('hint_a_played_sec'), rules=rules, tag=tag)
    sc = score.score(rec['pro_clip'], info['ours'], src_a=sa, src_b=sb, use_demucs=False, cache=paths.CACHE)
    M = json.load(open(info['meta_path']))
    base = os.path.splitext(info['ours'])[0]
    wav = next(c for c in (base + '_master.wav', base + '.wav', info['ours']) if os.path.exists(c))
    y, sr = sf.read(wav)
    return dict(info=info, sc=sc, y=y, sr=sr, blend_s=blend_s_of(info, M), wav=wav)


def cut(y, sr, t0, pre=PRE, dur=DUR):
    """Slice [t0-pre, t0-pre+dur). Raise if the render does not cover the window; never pad with silence."""
    a = int(round(max(0.0, t0 - pre) * sr)); n = int(round(dur * sr))
    if a >= len(y) or len(y) - a < n:
        avail = max(0, len(y) - a) / float(sr)
        raise RuntimeError(
            f'daily_export: render is shorter than the clip window: need {dur:.2f}s from '
            f'{max(0.0, t0 - pre):.2f}s but source is {len(y) / float(sr):.2f}s '
            f'(available after start {avail:.2f}s). Refusing to pad with silence.')
    sl = y[a:a + n]
    return sl, t0 - a / sr


def band_spans(ya, yb, sr, t0, t1):
    """1 s spans across the blend: level of (a-b) relative to a, in dB."""
    out = []
    for s in np.arange(t0, t1 - 1, 1.0):
        i, j = int(s * sr), int((s + 1) * sr)
        a = ya[i:j].mean(1) if ya.ndim == 2 else ya[i:j]; b = yb[i:j].mean(1) if yb.ndim == 2 else yb[i:j]
        n = min(len(a), len(b)); a, b = a[:n], b[:n]
        out.append(20 * np.log10(np.sqrt(np.mean((a - b) ** 2) + 1e-12) / np.sqrt(np.mean(a ** 2) + 1e-12)))
    return np.array(out)


def main(pick_id, date, pro_t0):
    require_clip_span()
    rec = {r['id']: r for r in T.load_recs()}[pick_id]
    rules = json.load(open(paths.RULES)); assert not rules.get('JOINT_PICKER')
    rj = copy.deepcopy(rules); rj['JOINT_PICKER'] = 1
    d = arm(rec, copy.deepcopy(rules), f'dx{date[-5:].replace("-", "")}d')
    j = arm(rec, rj, f'dx{date[-5:].replace("-", "")}j')
    sr = d['sr']
    # engine-vs-engine difference over the blend, both aligned at their own blend start
    yd, td = cut(d['y'], sr, d['blend_s']); yj, tj = cut(j['y'], sr, j['blend_s'])
    win_bars = max(d['info']['win'][4] or 16, j['info']['win'][4] or 16)
    bl_end = PRE + win_bars * RP._bar_sec(json.load(open(d['info']['meta_path']))) + 2
    diff = hop_diff(yd, yj, sr, start_s=PRE - 1, end_s=min(DUR, bl_end))
    spans = band_spans(yd, yj, sr, PRE - 1, min(DUR, bl_end))
    same_win = list(d['info']['win']) == list(j['info']['win'])
    near = (same_win and diff['mean'] < 1.0) or (diff['over_3db'] < 5 and diff['mean'] < 1.5)
    near = bool(near or (spans.size and np.median(spans) < -20))
    pro, psr = sf.read(rec['pro_clip'])
    if psr != sr:
        import librosa
        pro = librosa.resample(pro.T, orig_sr=psr, target_sr=sr).T
    yp, tp = cut(pro, sr, pro_t0)
    arms = [('pro', yp, tp), ('default', yd, td)] + ([] if near else [('joint', yj, tj)])
    if near:
        arms[1] = ('ours (default and joint agreed)', yd, td)
    rng = random.SystemRandom(); order = arms[:]; rng.shuffle(order)
    letters = 'ABC'[:len(order)]
    out = {}
    for L, (name, y, t) in zip(letters, order):
        check_shippable(y, sr, source_n=int(round(DUR * sr)), label=f'{L} ({name}) before tick')
        y2 = RP._tick(y, sr, t); y2, meas, gain = RP._loudness_match(y2, sr, RP.TARGET_LUFS)
        check_shippable(y2, sr, source_n=len(y), label=f'{L} ({name}) pre-write')
        wav = os.path.join(paths.DELIVER, f'daily_{date}_{L}.wav'); mp3 = wav[:-4] + '.mp3'
        sf.write(wav, y2, sr); RP._to_mp3(wav, mp3); os.remove(wav)
        try:
            check_shippable_file(mp3, source_n=None, label=f'{L} ({name}) {mp3}')
        except Exception:
            try:
                os.remove(mp3)
            except OSError:
                pass
            raise
        out[L] = dict(source=name, file=mp3, tick_s=round(t, 2))
    res = dict(date=date, pick_id=pick_id, pair=rec['pair'], letters=out, near_identical=near,
               engine_diff=dict(hop=diff, span_db_median=round(float(np.median(spans)), 2) if spans.size else None,
                                span_db_min=round(float(spans.min()), 2) if spans.size else None,
                                spans_below_m15=int((spans < -15).sum()), n_spans=int(spans.size), same_window=same_win),
               default=dict(fam=d['info']['fam'], win=d['info']['win'], score=d['sc']['score'], score_v2=d['sc'].get('score_v2'),
                            render=d['wav']),
               joint=dict(fam=j['info']['fam'], win=j['info']['win'], score=j['sc']['score'], score_v2=j['sc'].get('score_v2'),
                          render=j['wav'], margin=(j['info'].get('ridegate_info') or j['info'].get('ridegate') or {}).get('joint'),
                          src=(j['info'].get('ridegate_info') or j['info'].get('ridegate') or {}).get('joint_src'),
                          vetoes=(j['info'].get('ridegate_info') or j['info'].get('ridegate') or {}).get('joint_vetoes')),
               pro_clip=rec['pro_clip'], pro_blend_start_s=pro_t0,
               note=f'40 s clips, each from {PRE:.0f} s before its own blend start (tick there), -14 LUFS; engines blind from the two sources')
    kp = f'/workspace/private/daily_{date}_key.json'
    json.dump(res, open(kp, 'w'), indent=1, default=str)
    cleanup.drop_our_src2((d['info'].get('created') or []) + (j['info'].get('created') or []))
    print('EXPORT', json.dumps(dict(key=kp, near=near, n=len(out), files=[out[L]['file'] for L in letters],
                                    d=(d['info']['win'], d['sc']['score']), j=(j['info']['win'], j['sc']['score']),
                                    diff=res['engine_diff']), default=str), flush=True)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], float(sys.argv[3]))

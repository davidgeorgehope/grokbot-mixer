#!/usr/bin/env python3
"""Daily blind clips: pro vs the default engine (2026-12-05).

Renders the default engine blind from the two source tracks with rules.json, scores it against the pro clip, and writes
40 s clips, each starting 10 s before its own blend start with a short tick there, loudness-matched to -14 LUFS. The
render is cropped with enough audio after the blend (BB_MIN_AFTER_BLEND_S) so the 40 s window is covered even for a
short (e.g. 8-bar) window. cut() refuses to pad a short render with silence. A hard pre-ship check then fails if any
clip has trailing or internal digital silence over 0.5 s, or is shorter than the source slice.

Default is 2 clips A/B (pro + default) in random order. The joint picker arm is off; set DAILY_JOINT_ARM=1 to add it
(3 clips A/B/C when the engines differ, or 2 if they are near-identical). A later hill-climb winner can use the same
hook (DAILY_EXTRA_RULES=JSON, optional DAILY_EXTRA_NAME). Key goes to /workspace/private only (or DAILY_OUT under
DAILY_DRY=1). usage: python3 protrans/daily_export.py <pick_id> <date> <pro_blend_start_s_in_pro_clip>"""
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




def flag_on(name, env=None):
    v = (env or os.environ).get(name)
    return v is not None and str(v).strip().lower() not in ('', '0', 'false', 'none', 'no', 'off')


def joint_arm_on(env=None):
    """Opt-in joint-picker listen arm. Off by default (the listener 2026-12-05: retire it from the daily / research tests)."""
    return flag_on('DAILY_JOINT_ARM', env)


def extra_arm_specs(base_rules, env=None):
    """Optional extra listen arms, off by default. DAILY_JOINT_ARM=1 adds the joint picker.
    A later hill-climb winner can plug in through the same hook: DAILY_EXTRA_RULES='{"FLAG":1}'
    and optional DAILY_EXTRA_NAME=hillclimb."""
    env = env or os.environ
    out = []
    if joint_arm_on(env):
        r = copy.deepcopy(base_rules)
        r['JOINT_PICKER'] = 1
        out.append(('joint', r))
    raw = env.get('DAILY_EXTRA_RULES')
    if raw:
        r = copy.deepcopy(base_rules)
        r.update(json.loads(raw))
        out.append((env.get('DAILY_EXTRA_NAME') or 'extra', r))
    return out


def destinations(date, env=None):
    """Clip directory and key path. DAILY_DRY=1 (or DRY_RUN=1) writes under DAILY_OUT or /tmp/daily_export_dry
    and does not touch /workspace/private or deliver/protrans."""
    env = env or os.environ
    if flag_on('DAILY_DRY', env) or flag_on('DRY_RUN', env):
        root = env.get('DAILY_OUT') or '/tmp/daily_export_dry'
        os.makedirs(root, exist_ok=True)
        return root, os.path.join(root, f'daily_{date}_key.json')
    os.makedirs(paths.DELIVER, exist_ok=True)
    os.makedirs('/workspace/private', exist_ok=True)
    return paths.DELIVER, f'/workspace/private/daily_{date}_key.json'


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


def compare_engines(d, other, sr):
    """Hop and band difference of two engine cuts, aligned at each blend start."""
    yd, td = cut(d['y'], sr, d['blend_s']); yo, to = cut(other['y'], sr, other['blend_s'])
    win_bars = max(d['info']['win'][4] or 16, other['info']['win'][4] or 16)
    bl_end = PRE + win_bars * RP._bar_sec(json.load(open(d['info']['meta_path']))) + 2
    diff = hop_diff(yd, yo, sr, start_s=PRE - 1, end_s=min(DUR, bl_end))
    spans = band_spans(yd, yo, sr, PRE - 1, min(DUR, bl_end))
    same_win = list(d['info']['win']) == list(other['info']['win'])
    near = (same_win and diff['mean'] < 1.0) or (diff['over_3db'] < 5 and diff['mean'] < 1.5)
    near = bool(near or (spans.size and np.median(spans) < -20))
    return yd, td, yo, to, near, dict(
        hop=diff, span_db_median=round(float(np.median(spans)), 2) if spans.size else None,
        span_db_min=round(float(spans.min()), 2) if spans.size else None,
        spans_below_m15=int((spans < -15).sum()), n_spans=int(spans.size), same_window=same_win)


def listen_list(yp, tp, yd, td, extras):
    """[(name, y, tick)]. extras: [(name, yo, to, near)]. Near-identical extras are folded into the default label."""
    arms = [('pro', yp, tp), ('default', yd, td)]
    agreed = []
    for name, yo, to, near in extras:
        if near:
            agreed.append(name)
        else:
            arms.append((name, yo, to))
    if agreed:
        arms[1] = ('ours (default and ' + ' and '.join(agreed) + ' agreed)', yd, td)
    return arms


def arm_record(a):
    rec = dict(fam=a['info']['fam'], win=a['info']['win'], score=a['sc']['score'],
               score_v2=a['sc'].get('score_v2'), render=a['wav'])
    rg = a['info'].get('ridegate_info') or a['info'].get('ridegate') or {}
    if rg.get('joint') is not None or rg.get('joint_src') is not None:
        rec.update(margin=rg.get('joint'), src=rg.get('joint_src'), vetoes=rg.get('joint_vetoes'))
    return rec


def ship(date, arms, sr, res):
    """Write loudness-matched mp3s, run the pre-ship silence check, write the key. Returns (key_path, letters_out)."""
    clip_dir, kp = destinations(date)
    rng = random.SystemRandom(); order = arms[:]; rng.shuffle(order)
    letters = 'ABCDEFG'[:len(order)]
    out = {}
    for L, (name, y, t) in zip(letters, order):
        check_shippable(y, sr, source_n=int(round(DUR * sr)), label=f'{L} ({name}) before tick')
        y2 = RP._tick(y, sr, t); y2, meas, gain = RP._loudness_match(y2, sr, RP.TARGET_LUFS)
        check_shippable(y2, sr, source_n=len(y), label=f'{L} ({name}) pre-write')
        wav = os.path.join(clip_dir, f'daily_{date}_{L}.wav'); mp3 = wav[:-4] + '.mp3'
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
    res = dict(res, letters=out)
    os.makedirs(os.path.dirname(kp) or '.', exist_ok=True)
    json.dump(res, open(kp, 'w'), indent=1, default=str)
    return kp, out, letters


def main(pick_id, date, pro_t0):
    require_clip_span()
    rec = {r['id']: r for r in T.load_recs()}[pick_id]
    rules = json.load(open(paths.RULES)); assert not rules.get('JOINT_PICKER')
    tag = f'dx{date[-5:].replace("-", "")}'
    d = arm(rec, copy.deepcopy(rules), tag + 'd')
    rendered = [d]
    extras_cut = []
    engine_diff = None
    near_any = False
    sr = d['sr']
    yd, td = cut(d['y'], sr, d['blend_s'])
    for name, rr in extra_arm_specs(rules):
        a = arm(rec, rr, tag + name[:1])
        rendered.append(a)
        yd, td, yo, to, near, ed = compare_engines(d, a, sr)
        extras_cut.append((name, yo, to, near))
        engine_diff = ed
        near_any = near_any or near
    pro, psr = sf.read(rec['pro_clip'])
    if psr != sr:
        import librosa
        pro = librosa.resample(pro.T, orig_sr=psr, target_sr=sr).T
    yp, tp = cut(pro, sr, pro_t0)
    arms = listen_list(yp, tp, yd, td, extras_cut)
    res = dict(date=date, pick_id=pick_id, pair=rec['pair'], near_identical=near_any,
               engine_diff=engine_diff, default=arm_record(d),
               joint_arm=joint_arm_on(), extra_arms=[n for n, *_ in extras_cut],
               pro_clip=rec['pro_clip'], pro_blend_start_s=pro_t0,
               note=f'40 s clips, each from {PRE:.0f} s before its own blend start (tick there), -14 LUFS; engines blind from the two sources')
    for name, a in zip([n for n, *_ in extras_cut], rendered[1:]):
        res[name] = arm_record(a)
    created = []
    for a in rendered:
        created += a['info'].get('created') or []
    kp, out, letters = ship(date, arms, sr, res)
    cleanup.drop_our_src2(created)
    extra_scores = {n: (res[n]['win'], res[n]['score']) for n in res.get('extra_arms', []) if n in res}
    print('EXPORT', json.dumps(dict(key=kp, near=near_any, n=len(out), files=[out[L]['file'] for L in letters],
                                    d=(d['info']['win'], d['sc']['score']), extras=extra_scores,
                                    joint_arm=joint_arm_on(), diff=engine_diff), default=str), flush=True)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], float(sys.argv[3]))

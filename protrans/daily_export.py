#!/usr/bin/env python3
"""Daily blind clips: pro + default engine + JOINT_PICKER=1 engine for one protrans pick (2026-11-28).

Renders both engines blind from the two source tracks with rules.json (JOINT_PICKER only on the joint arm, pack
replica/joint_pack), scores each against the pro clip, measures whether the two engine renders differ across the blend
(render_joint_ab.hop_diff on 0.1 s hops, plus 1 s band-diff spans), and writes 40 s clips, each starting 10 s before its
own blend start with a short tick there, loudness-matched to -14 LUFS. Near-identical engines -> 2 clips (pro + ours),
else 3 clips A/B/C in random order. Key goes to /workspace/private only.
usage: python3 protrans/daily_export.py <pick_id> <date> <pro_blend_start_s_in_pro_clip>"""
import copy, json, os, random, sys
import numpy as np, soundfile as sf
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H); sys.path.insert(0, os.path.join(H, 'replica'))
import paths, recreate, score, cleanup, render_planner_clips as RP
import run_admitted_tune as T
from render_joint_ab import hop_diff

PRE, DUR = 10.0, 40.0


def arm(rec, rules, tag):
    sa = os.path.join(paths.LIB, rec['a']['yt'] + '.m4a'); sb = os.path.join(paths.LIB, rec['b']['yt'] + '.m4a')
    info = recreate.recreate(rec['a']['yt'], rec['b']['yt'], sa, sb,
                             hint_a_played_sec=(rec.get('window') or {}).get('hint_a_played_sec'), rules=rules, tag=tag)
    sc = score.score(rec['pro_clip'], info['ours'], src_a=sa, src_b=sb, use_demucs=False, cache=paths.CACHE)
    M = json.load(open(info['meta_path']))
    base = os.path.splitext(info['ours'])[0]
    wav = next(c for c in (base + '_master.wav', base + '.wav', info['ours']) if os.path.exists(c))
    y, sr = sf.read(wav)
    return dict(info=info, sc=sc, y=y, sr=sr, blend_s=8 * RP._bar_sec(M), wav=wav)


def cut(y, sr, t0):
    a = int(round(max(0.0, t0 - PRE) * sr)); n = int(round(DUR * sr))
    sl = y[a:a + n]
    if len(sl) < n:
        pad = np.zeros((n - len(sl),) + sl.shape[1:], dtype=sl.dtype); sl = np.concatenate([sl, pad])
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
        y2 = RP._tick(y, sr, t); y2, meas, gain = RP._loudness_match(y2, sr, RP.TARGET_LUFS)
        wav = os.path.join(paths.DELIVER, f'daily_{date}_{L}.wav'); mp3 = wav[:-4] + '.mp3'
        sf.write(wav, y2, sr); RP._to_mp3(wav, mp3); os.remove(wav)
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

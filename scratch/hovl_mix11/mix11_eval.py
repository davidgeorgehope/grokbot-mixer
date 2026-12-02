"""Mix 11 v4 (the mix the listener loved): every blend rendered as a clip through the real chain (blend_gate: master at 9.0 + the
blend guardrails/tests), BAND_EQ_HIGHS_OVL off (== shipped, 24/24 identical params) vs on. Per blend: gate verdict both arms,
drum-overlap metrics (dd_metrics), spectral collision/continuity, and the audible difference between the two clips
(per-bar band levels over the blend bars, loudness-matched)."""
import json, os, sys, glob, subprocess, numpy as np
sys.path[:0] = ['/workspace/mixes/src2', '/workspace/mixes/protrans/research_1202/drum_density']
os.chdir('/workspace/mixes/src2')
import blend_gate as BG, dd_metrics as DDM, spectral_score as SS
from engine import BS, SR
NUD = 'nudge08_r9c.json'; OUTJ = '/workspace/mixes/scratch/hovl_mix11/mix11_eval.json'
Moff = json.load(open('_bg_m11hovl_off_dry_meta.json')); Mon = json.load(open('_bg_m11hovl_on_dry_meta.json'))
BANDS = dict(bass=(20, 150), snare_body=(150, 400), mids=(150, 2000), crack=(1000, 5000), highs=(2000, 16000), hats=(6000, 16000))


def bars_db(path, n0, n1):
    import soundfile as sf
    y, sr = sf.read(path); m = y.mean(1) if y.ndim == 2 else y; L = int(round(BS)); out = {k: [] for k in BANDS}
    for j in range(n0, n1):
        seg = m[int(round(j * BS)):int(round(j * BS)) + L]
        S = np.abs(np.fft.rfft(seg * np.hanning(len(seg)))) ** 2; f = np.fft.rfftfreq(len(seg), 1 / sr)
        for k, (lo, hi) in BANDS.items():
            out[k].append(10 * np.log10(S[(f >= lo) & (f < hi)].sum() + 1e-12))
    return {k: np.array(v) for k, v in out.items()}


def lufs(p):
    r = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', p, '-af', 'ebur128', '-f', 'null', '-'], capture_output=True, text=True)
    return float([l for l in r.stderr.splitlines() if 'I:' in l][-1].split()[1])


rows = json.load(open(OUTJ)) if os.path.exists(OUTJ) else []
done = {r['i'] for r in rows}
for i in range(len(Moff['trans'])):
    if i in done:
        continue
    t = Moff['trans'][i]; r = dict(i=i, a=t['a'], b=t['b'], L=t['end_bar'] - t['start_bar'],
                                    end_db=[Moff['trans'][i]['band_eq']['params']['highs.out.end_db'], Mon['trans'][i]['band_eq']['params']['highs.out.end_db']])
    clips = {}
    for arm, M in (('off', Moff), ('on', Mon)):
        g = BG.gate_blend(M, i, 9.0, NUD, use_cache=False, keep=True)
        r[arm] = dict(ok=g['ok'], blend_fails=sorted({f['check'] for f in g['blend_fails']}), mix_level=sorted({f['check'] for f in g.get('mix_level') or []}),
                      dd=DDM.metrics(M, i))
        try:
            res, _, _, _ = SS.score_mix_transition(M, i); r[arm]['spec'] = {k: round(float(res[k]), 4) for k in ('Scol', 'Scty') if res.get(k) is not None}
        except Exception as ex:
            r[arm]['spec'] = dict(error=str(ex)[-150:])
        clips[arm] = f"{BG.CLIPS}/bg_{g['key']}_c"
    s0, s1 = BG.clip_bounds(Moff, i); b0, b1 = int(t['start_bar'] - s0), int(t['end_bar'] - s0)
    mo, mn = clips['off'] + '.mp3', clips['on'] + '.mp3'
    lo_, ln_ = lufs(mo), lufs(mn)
    A = bars_db(mo, b0, b1); B = bars_db(mn, b0, b1)
    d = {k: (B[k] - (ln_ - lo_)) - A[k] for k in BANDS}   # loudness-matched new - old per blend bar
    r['diff'] = {k: dict(mean_abs=round(float(np.mean(np.abs(v))), 2), min=round(float(v.min()), 2), max=round(float(v.max()), 2)) for k, v in d.items()}
    r['tilt_hats_minus_mids'] = dict(mean_abs=round(float(np.mean(np.abs(d['hats'] - d['mids']))), 2), max_abs=round(float(np.max(np.abs(d['hats'] - d['mids']))), 2))
    r['lufs'] = [lo_, ln_]
    for c in clips.values():
        for f in glob.glob(c + '*'):
            os.remove(f) if os.path.isfile(f) else None
    rows.append(r); json.dump(rows, open(OUTJ, 'w'), indent=1)
    print(i, r['a'], '>', r['b'], 'L', r['L'], 'end_db', r['end_db'], 'gate', r['off']['ok'], r['on']['ok'], r['off']['blend_fails'], r['on']['blend_fails'],
          'hats', r['diff']['hats'], 'tilt', r['tilt_hats_minus_mids'], 'dd', r['off']['dd'].get('out_hi_ovl'), r['on']['dd'].get('out_hi_ovl'), flush=True)
print('ALLDONE', len(rows))

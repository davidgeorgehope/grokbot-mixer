#!/usr/bin/env python3
"""Blind A/B for BAND_EQ_NEVER_RIDE (2026-11-30): render one dev27 pair twice on the SAME window (live default vs
BAND_EQ_NEVER_RIDE=1), measure that the two differ audibly, cut both from the real blend window and write plainly labelled
A/B clips + a private answer key.  usage: make_ab_1130.py <pair_id> <engine d|j>"""
import json, os, sys, random, subprocess
import numpy as np
sys.path[:0] = ['/workspace/mixes/protrans/replica', '/workspace/mixes/protrans']
import measure_sx_1128 as SX
M = SX.M
pid, eng = sys.argv[1], sys.argv[2]
OUTD = '/workspace/mixes/deliver/research/2026-11-30'
KEY = '/workspace/private/research_2026-11-30_answer_key.json'
os.makedirs(OUTD, exist_ok=True); os.makedirs(os.path.dirname(KEY), exist_ok=True)
meas = json.load(open(f'/workspace/mixes/protrans/research_1130/eval_never_ride/measure_dev27_{eng}_base.json'))
win = meas['picks'][pid]['win']
p = next(x for x in M.DEV_PAIRS if x['id'] == pid)
import st_pin
os.environ['PROTRANS_SRC2'] = st_pin.ensure_shadow()
import paths, recreate, blend_bench as BB
import soundfile as sf
os.chdir(paths.SRC2)
BB.SCR = '/tmp/protrans_bench'; os.makedirs(BB.SCR, exist_ok=True)
os.environ['RIDEGATE_WIN'] = json.dumps(list(win)); os.environ.pop('BAND_EQ_PICK', None)
base = {'BAND_EQ': 1, 'HARD_FALLBACK': 0}
if eng == 'j':
    base.update(JOINT_PICKER=1, JOINT_V24LB=1)
arms = {'default': dict(base), 'never_ride': dict(base, BAND_EQ_NEVER_RIDE=1)}
out = {}
for name, delta in arms.items():
    rules = recreate.load_rules(); rules.update(delta)
    c = dict(fam='ridegate_live', win=win, env=recreate.apply_rules(rules))
    dk, meta = BB.render(c, p['a']['yt'], p['b']['yt'], f'nrideab_{name}')
    y, sr = sf.read(f"{BB.SCR}/nrideab_{name}_master.wav")
    out[name] = dict(y=y, sr=sr, snip=c['snip'], bar=meta['bar_sec'], in_bass=(meta['trans'][0].get('band_eq') or {}).get('in_bass'))
sn = out['default']['snip']; bar = out['default']['bar']; sr = out['default']['sr']
assert sn == out['never_ride']['snip'], 'windows differ'
t_bs = (sn['start'] - sn['s0']) * bar; t_be = (sn['end'] - sn['s0']) * bar
# audible-difference check on the blend window: per-bar band levels
from scipy.signal import butter, sosfiltfilt
def bands(y):
    m = y.mean(1) if y.ndim > 1 else y
    lo = sosfiltfilt(butter(4, 150, 'low', fs=sr, output='sos'), m)
    nb = int(len(m) / (bar * sr))
    f = lambda z: np.array([10 * np.log10(np.mean(z[int(k * bar * sr):int((k + 1) * bar * sr)] ** 2) + 1e-12) for k in range(nb)])
    return f(m), f(lo)
fa, la = bands(out['default']['y']); fb, lb = bands(out['never_ride']['y'])
n = min(len(la), len(lb)); k0, k1 = int(sn['start'] - sn['s0']), int(sn['end'] - sn['s0'])
dlo = np.abs(la[:n] - lb[:n]); dfull = np.abs(fa[:n] - fb[:n])
bars_3db = int((dlo[k0:k1] >= 3.0).sum())
diff = dict(lows_absdiff_db_per_bar=[round(float(x), 2) for x in dlo[k0:k1]], lows_max_db=round(float(dlo[k0:k1].max()), 2),
            lows_bars_ge_3db=bars_3db, full_max_db=round(float(dfull[k0:k1].max()), 2), blend_bars=k1 - k0)
print('DIFF', json.dumps(diff))
if bars_3db < 3:
    raise SystemExit(f'A and B are too close (only {bars_3db} blend bars differ by >=3 dB in the lows); not delivering')
# clip: 8 bars before the blend start to 8 bars after the blend end (both arms identical outside the blend)
c0 = max(0.0, t_bs - 8 * bar); c1 = min(len(out['default']['y']) / sr, t_be + 8 * bar)
lab = ['default', 'never_ride']; random.SystemRandom().shuffle(lab)
files = {}
for L, arm in zip(('A', 'B'), lab):
    y = out[arm]['y'][int(c0 * sr):int(c1 * sr)]
    wav = f'/tmp/nrideab_{L}.wav'; sf.write(wav, y, sr)
    mp3 = f'{OUTD}/{L}.mp3'
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', wav, '-b:a', '192k', mp3], check=True); os.remove(wav)
    files[L] = mp3
mmss = lambda s: f'{int(s // 60)}:{s % 60:04.1f}'
info = dict(pair=p['id'], title=f"{p['a']['title']} -> {p['b']['title']}", engine=eng, win=win,
            blend_start_in_clip=mmss(t_bs - c0), blend_end_in_clip=mmss(t_be - c0), clip_len=mmss(c1 - c0), diff=diff)
json.dump(dict(info, key={L: arm for L, arm in zip(('A', 'B'), lab)}, in_bass={a: out[a]['in_bass'] for a in out}), open(KEY, 'w'), indent=1)
open(f'{OUTD}/README.txt', 'w').write(
    f"Blind A/B, one blend: {info['title']}\n"
    f"Blend starts at {info['blend_start_in_clip']} in each clip (ends {info['blend_end_in_clip']}); clip {info['clip_len']}.\n"
    "A: one version of the bass handoff.  B: the other version.  Same window, same tracks, same everything else.\n"
    "Rate A and B separately (1-5), then say which you prefer.\n")
for k in ('default', 'never_ride'):
    for ext in ('.mp3', '_master.wav', '_raw.wav', '_plan.json', '_dry_meta.json'):
        try: os.remove(f'{BB.SCR}/nrideab_{k}{ext}')
        except OSError: pass
print('CLIPS', json.dumps(files), json.dumps(info))

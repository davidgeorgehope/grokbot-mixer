"""Blind A/B: shipped Mix 12 vs BAND_EQ_HIGHS_OVL=1 re-render of blend 12 only (same plan, loop, faders, bass; only
highs.out.end_db 6.0 -> 0.0). Mix bars 1592-1621 (36:36-37:16, 40 s), loudness matched, 320k. Audibility measured on the
blend bars before writing: per-bar band levels new-old (loudness matched)."""
import subprocess, re, json, random, os, shutil, numpy as np
from scipy.signal import butter, sosfilt
BAR = 240 / 174; B0, NB = 1592, 29
OLD = '/workspace/mixes/src2/mix12.mp3'; NEW = '/workspace/mixes/src2/rca_remedy_hovl_clip.mp3'; NEW_OFS = B0 - 1584
def cut(src, ss, dst, gain=0.0):
    subprocess.check_call(['ffmpeg', '-v', 'error', '-y', '-ss', f'{ss:.3f}', '-t', f'{NB * BAR:.3f}', '-i', src, '-af', f'volume={gain}dB', '-ar', '44100', '-c:a', 'libmp3lame', '-b:a', '320k', dst])
def lufs(p):
    r = subprocess.run(['ffmpeg', '-nostats', '-i', p, '-af', 'ebur128', '-f', 'null', '-'], capture_output=True, text=True); return float(re.findall(r'I:\s+(-?\d+\.\d) LUFS', r.stderr)[-1])
def pcm(p):
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', p, '-f', 'f32le', '-ac', '1', '-ar', '44100', '-'], capture_output=True, check=True); return np.frombuffer(r.stdout, np.float32)
def bars(x, lo, hi):
    z = sosfilt(butter(4, [lo, min(hi, 21000)], 'bandpass', fs=44100, output='sos'), x)
    return np.array([20 * np.log10(np.sqrt(np.mean(z[int(i * BAR * 44100):int((i + 1) * BAR * 44100)] ** 2)) + 1e-9) for i in range(NB)])
cut(OLD, B0 * BAR, '/tmp/o.mp3'); cut(NEW, NEW_OFS * BAR, '/tmp/n.mp3')
lo, ln = lufs('/tmp/o.mp3'), lufs('/tmp/n.mp3'); tgt = min(lo, ln)
cut(OLD, B0 * BAR, '/tmp/om.mp3', tgt - lo); cut(NEW, NEW_OFS * BAR, '/tmp/nm.mp3', tgt - ln)
xo, xn = pcm('/tmp/om.mp3'), pcm('/tmp/nm.mp3'); n = min(len(xo), len(xn)); xo, xn = xo[:n], xn[:n]
BANDS = dict(bass=(30, 150), snare_body=(150, 400), mids=(150, 2000), crack=(1000, 5000), highs=(2000, 16000), hats=(6000, 16000))
D = {k: bars(xn, *v) - bars(xo, *v) for k, v in BANDS.items()}
ov = slice(1607 - B0, 1614 - B0)   # the 7 both-kits bars
rep = dict(lufs=[lo, ln], corr=round(float(np.corrcoef(xo, xn)[0, 1]), 3),
           per_bar={k: [round(float(v), 1) for v in d] for k, d in D.items()},
           overlap_1607_1613={k: round(float(np.mean(d[ov])), 2) for k, d in D.items()},
           tilt_hats_minus_mids_1607_1613=round(float(np.mean(D['hats'][ov] - D['mids'][ov])), 2))
# audible (criterion set after the earlier 12-bar-mean test, which averaged in unchanged bars) = hats moves >= 1.5 dB on >= 4 consecutive blend bars AND hats-vs-body tilt >= 3 dB there
run = best = 0
for v in D['hats'][1600 - B0:1616 - B0]:
    run = run + 1 if abs(v) >= 1.5 else 0; best = max(best, run)
rep['hats_run_bars_ge_1p5db'] = best
rep['audible'] = bool(best >= 4 and abs(rep['tilt_hats_minus_mids_1607_1613']) >= 3.0)
print(json.dumps({k: v for k, v in rep.items() if k != 'per_bar'}, indent=1))
json.dump(rep, open('ab_measure_hovl.json', 'w'), indent=1)
if rep['audible']:
    order = ['old', 'new']; random.SystemRandom().shuffle(order); files = {}
    for lab, w in zip('AB', order):
        shutil.copy('/tmp/om.mp3' if w == 'old' else '/tmp/nm.mp3', f'/workspace/mixes/deliver/mix12/rca_remedy/Drums {lab}.mp3'); files[lab] = w
    desc = dict(old='shipped Mix 12 (pack_v4: outgoing highs knob +6 dB under the incoming kit, bars 1607-1613)',
                new='candidate BAND_EQ_HIGHS_OVL=1: outgoing highs knob 0 dB (pro overlap value); everything else identical (plan, loop, faders, bass, mids)')
    json.dump({'A': desc[files['A']], 'B': desc[files['B']], 'map': files, 'span': 'mix bars 1592-1621 (36:36-37:16), loudness matched, 320k',
               'measure': rep['overlap_1607_1613']}, open('/workspace/private/mix12_remedy_drums_ab_key.json', 'w'), indent=1)
    print('written Drums A/B')
for f in ('/tmp/o.mp3', '/tmp/n.mp3', '/tmp/om.mp3', '/tmp/nm.mp3'):
    os.remove(f)

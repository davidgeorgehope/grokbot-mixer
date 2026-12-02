#!/usr/bin/env python3
"""Mix 12 Deeper -> Sweet Lies A/B. usage: ab_deeper.py <new_full_mix.mp3> <new_meta.json>
Old = r1e render (mix12_archive/_old_r1e_mix12_gain9_fullmix_backup.mp3), blend bars 1008-1024, clip from blend start+4 bars, 20 s.
New = same relative span from the new render. Loudness-matched (gain on the louder only never boosts), labelled A/B at random, key in /workspace/private."""
import json, os, random, re, subprocess, sys, shutil
import numpy as np
OLD = '/workspace/mixes/src2/mix12_gain9.mp3'
OLDMETA = '/workspace/mixes/mix12_archive/_old_r1e_mix12_meta.json'
OUT = '/workspace/mixes/deliver/ab/mix12_deeper'
KEY = '/workspace/private/mix12_deeper_ab_key.json'
A_, B_ = 'F1NCnCxyhqc', 'OYzCe1T_Gpg'
def tr(meta):
    for t in meta['trans']:
        if t['a'] == A_ and t['b'] == B_:
            return t
def span(meta):
    t = tr(meta); bs = meta['bar_sec']
    return t, (t['start_bar'] + 4) * bs, bs
def cut(src, ss, dst, gain_db=0.0):
    af = f'volume={gain_db}dB' if gain_db else 'anull'
    subprocess.check_call(['ffmpeg', '-v', 'error', '-y', '-ss', f'{ss:.3f}', '-t', '20', '-i', src, '-af', af, '-ar', '44100', '-c:a', 'libmp3lame', '-b:a', '320k', dst])
def pcm(path):
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-f', 'f32le', '-ac', '1', '-ar', '22050', '-'], capture_output=True, check=True)
    return np.frombuffer(r.stdout, np.float32)
def lufs(path):
    r = subprocess.run(['ffmpeg', '-nostats', '-i', path, '-af', 'ebur128', '-f', 'null', '-'], capture_output=True, text=True)
    m = re.findall(r'I:\s+(-?\d+\.\d) LUFS', r.stderr)
    return float(m[-1])
def env(x, w=22050 // 2):
    n = len(x) // w
    return 20 * np.log10(np.maximum(np.sqrt((x[:n * w].reshape(n, w) ** 2).mean(1)), 1e-6))
def main():
    new_mp3, new_meta = sys.argv[1], json.load(open(sys.argv[2]))
    old_meta = json.load(open(OLDMETA))
    to, so, _ = span(old_meta); tn, sn, bsn = span(new_meta)
    print('old trans', {k: to[k] for k in ('start_bar', 'swap_bar', 'end_bar')}, 'clip start', round(so, 2))
    print('new trans', {k: tn[k] for k in ('start_bar', 'swap_bar', 'end_bar')}, 'clip start', round(sn, 2))
    os.makedirs(OUT, exist_ok=True)
    cut(OLD, so, '/tmp/ab_old.mp3'); cut(new_mp3, sn, '/tmp/ab_new.mp3')
    lo, ln = lufs('/tmp/ab_old.mp3'), lufs('/tmp/ab_new.mp3')
    tgt = min(lo, ln)
    cut(OLD, so, '/tmp/ab_old_m.mp3', tgt - lo); cut(new_mp3, sn, '/tmp/ab_new_m.mp3', tgt - ln)
    xo, xn = pcm('/tmp/ab_old_m.mp3'), pcm('/tmp/ab_new_m.mp3')
    n = min(len(xo), len(xn)); eo, en = env(xo[:n]), env(xn[:n])
    corr = float(np.corrcoef(xo[:n], xn[:n])[0, 1]); d = float(np.sqrt(np.mean((xo[:n] - xn[:n]) ** 2)) / (np.sqrt(np.mean(xo[:n] ** 2)) + 1e-9))
    m = dict(lufs_old=lo, lufs_new=ln, matched_to=tgt, waveform_corr=corr, diff_rms_rel=d,
             env_max_abs_diff_db=float(np.abs(eo - en).max()), env_mean_abs_diff_db=float(np.abs(eo - en).mean()),
             old_env_db=[round(float(v), 1) for v in eo], new_env_db=[round(float(v), 1) for v in en])
    # spectral difference of the mean log-spectra
    def spec(x):
        s = np.abs(np.fft.rfft(x[:n] * np.hanning(n))) + 1e-9
        f = np.fft.rfftfreq(n, 1 / 22050)
        return np.array([20 * np.log10(s[(f >= a) & (f < b)].mean()) for a, b in ((20, 150), (150, 600), (600, 2500), (2500, 10000))])
    m['band_db_old_new_(low,lowmid,mid,high)'] = [list(np.round(spec(xo), 1)), list(np.round(spec(xn), 1))]
    audible = corr < 0.9 and m['env_mean_abs_diff_db'] >= 1.0
    m['audibly_different'] = bool(audible)
    print(json.dumps({k: v for k, v in m.items() if 'env_db' not in k}, indent=1))
    random.seed(os.urandom(8)); order = ['old', 'new']; random.shuffle(order)
    files = {}
    for lab, which in zip('AB', order):
        dst = f'{OUT}/mix12_deeper_{lab}.mp3'; shutil.copy(f'/tmp/ab_{which}_m.mp3', dst); files[lab] = which
    json.dump(dict(key=files, meaning={'old': 'r1e render, Deeper exit n,144 (dump mid-drop, bar 144 of 153)', 'new': os.environ.get('NEW_DESC', 'new r1i plan render')},
                   clip='20 s from blend start+4 bars; loudness matched', metrics=m, files={l: f'{OUT}/mix12_deeper_{l}.mp3' for l in 'AB'}), open(KEY, 'w'), indent=1)
    os.chmod(KEY, 0o600)
    print('staged', OUT, 'key', KEY, '(not printed)')
main()

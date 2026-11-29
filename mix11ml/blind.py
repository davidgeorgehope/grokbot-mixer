#!/usr/bin/env python3
"""Blind A/B between the two Mix 11 engines (default d6 vs joint ML), matched blends. Key -> /workspace/private/AB_mix11_engines_key.json (never printed here).
Picks the (up to) 4 most audibly different blends by source-bar overlap of both decks' windows + blend-length change, skips near-identical pairs,
cuts ~40 s clips (same length in both) around each blend, assigns A/B at random per pair, writes clips + diagnostic PNGs to deliver/protrans/mix11_engines/."""
import json, os, sys, random, secrets, subprocess, shutil
import numpy as np
R = '/workspace/mixes'; OUT = f'{R}/deliver/protrans/mix11_engines'; os.makedirs(OUT, exist_ok=True)
P0 = json.load(open(f'{R}/src2/plan_mix11_d6.json')); P1 = json.load(open(f'{R}/src2/plan_mix11_ml.json'))
M0 = json.load(open(f'{R}/deliver/11/mix11_d_meta.json')); M1 = json.load(open(f'{R}/deliver/11ml/mix11_ml_meta.json'))
MP = dict(default=f'{R}/deliver/11/mix11_d.mp3', ml=f'{R}/deliver/11ml/mix11_ml.mp3')
BAR = M0['bar_sec']; assert abs(BAR - M1['bar_sec']) < 1e-6


def spans(w):
    e, ib, X = int(w[1]), int(w[3]), int(w[4]); return (e - X, e), (ib, ib + X), X


def jac(a, b):
    i = max(0, min(a[1], b[1]) - max(a[0], b[0])); u = (a[1] - a[0]) + (b[1] - b[0]) - i; return i / u if u else 1.0


rows = []
for i in range(len(P0) - 1):
    a0, b0, x0 = spans(P0[i]['out_win']); a1, b1, x1 = spans(P1[i]['out_win'])
    ja, jb = jac(a0, a1), jac(b0, b1)
    rows.append(dict(blend=i, a=P0[i]['id'], b=P0[i + 1]['id'], default=P0[i]['out_win'], ml=P1[i]['out_win'], jac_a=round(ja, 2), jac_b=round(jb, 2),
                     dX=abs(x0 - x1), score=round(1 - (ja + jb) / 2 + abs(x0 - x1) / 32, 3), same=P0[i]['out_win'] == P1[i]['out_win']))
n_same = sum(r['same'] for r in rows); n_diff = len(rows) - n_same
near = [r for r in rows if not r['same'] and r['score'] < 0.25]
cand = sorted([r for r in rows if r['score'] >= 0.25], key=lambda r: -r['score'])[:4]
print(f'{len(rows)} blends: {n_same} identical windows, {n_diff} differ, {len(near)} near-identical (score<0.25), {len(cand)} meaningfully different picked')
tr0, tr1 = M0['trans'], M1['trans']; rnd = random.Random(secrets.randbits(64)); key = dict(pairs=[], note='A/B per pair assigned at random; keep private')
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
def cut(src, t0, dur, dst):
    subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-ss', f'{t0:.3f}', '-t', f'{dur:.3f}', '-i', src, '-af', f'afade=t=in:d=0.03,afade=t=out:st={dur-0.05:.3f}:d=0.05', '-c:a', 'libmp3lame', '-b:a', '192k', dst], check=True)
def curves(path):
    raw = subprocess.run(['ffmpeg', '-loglevel', 'error', '-i', path, '-f', 'f32le', '-ac', '1', '-ar', '22050', '-'], capture_output=True).stdout
    y = np.frombuffer(raw, np.float32); h = 22050 // 4; n = len(y) // h
    return 20 * np.log10(np.sqrt((y[:n * h].reshape(n, h) ** 2).mean(1)) + 1e-6), y
order = []
for k, r in enumerate(cand, 1):
    i = r['blend']; t0_, t1_ = tr0[i], tr1[i]
    d0 = (t0_['end_bar'] - t0_['start_bar']) * BAR; d1 = (t1_['end_bar'] - t1_['start_bar']) * BAR
    L = max(40.0, max(d0, d1) + 12.0); eng = ['default', 'ml']; rnd.shuffle(eng)
    pair = dict(pair=k, blend=i, a=r['a'], b=r['b'], A=eng[0], B=eng[1], len_s=round(L, 1), windows=dict(default=r['default'], ml=r['ml']), score=r['score'])
    figs = []
    for lab, e in zip('AB', eng):
        t = t0_ if e == 'default' else t1_; d = d0 if e == 'default' else d1
        s = max(0.0, t['start_bar'] * BAR - (L - d) * 0.4); dst = f'{OUT}/pair{k}_{lab}.mp3'; cut(MP[e], s, L, dst)
        assert os.path.getsize(dst) < 25e6
        db, y = curves(dst); figs.append((lab, db, y, (t['start_bar'] * BAR - s, t['end_bar'] * BAR - s)))
        src_png = f"{R}/deliver/{'11' if e == 'default' else '11ml'}/diagnostics"
        pngs = [f for f in os.listdir(src_png) if f.startswith(f'blend{i:02d}_') and f.endswith('.png')]
        if pngs: shutil.copy(f'{src_png}/{pngs[0]}', f'{OUT}/pair{k}_{lab}_blenddiag.png')
    fig, ax = plt.subplots(2, 2, figsize=(14, 6.5))
    for c, (lab, db, y, (b0, b1)) in enumerate(figs):
        ax[0, c].plot(np.arange(len(db)) / 4, db, lw=.8); ax[0, c].axvspan(b0, b1, color='orange', alpha=.2); ax[0, c].set_title(f'Clip {lab}: level (dB), blend shaded'); ax[0, c].set_ylim(-45, -5)
        ax[1, c].specgram(y, NFFT=2048, Fs=22050, noverlap=1024, cmap='magma', vmin=-110); ax[1, c].axvline(b0, c='w', lw=.6); ax[1, c].axvline(b1, c='w', lw=.6); ax[1, c].set_ylim(0, 8000)
    fig.suptitle(f'Pair {k}: same two tracks, same {L:.0f} s span'); fig.tight_layout(); fig.savefig(f'{OUT}/pair{k}_compare.png', dpi=90); plt.close(fig)
    key['pairs'].append(pair); order += [f'pair{k}_A.mp3', f'pair{k}_B.mp3', f'pair{k}_compare.png', f'pair{k}_A_blenddiag.png', f'pair{k}_B_blenddiag.png']
key['summary'] = dict(blends=len(rows), identical=n_same, differ=n_diff, near_identical=len(near), picked=len(cand), all=rows)
json.dump(key, open('/workspace/private/AB_mix11_engines_key.json', 'w'), indent=1); os.chmod('/workspace/private/AB_mix11_engines_key.json', 0o600)
json.dump(dict(send_order=[f for f in order if os.path.exists(f'{OUT}/{f}')]), open(f'{OUT}/send_order.json', 'w'), indent=1)
print('send order:', [f for f in order if os.path.exists(f'{OUT}/{f}')])

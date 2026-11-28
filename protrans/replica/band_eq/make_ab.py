#!/usr/bin/env python3
"""A/B clips for listener: the same blend (same pair, same window) rendered with the current EQ and with BAND_EQ (learned
channel faders + low/mid/high knobs). Labels randomised per pair; key -> /workspace/private/band_eq_ab_key_1128.json.
PNG per clip: 4 lanes (fader, low, mid, high) for each deck. Inputs: the kept renders of the b0 (off) and b1 (on) arms."""
import json, os, random, subprocess, sys, numpy as np
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
J = '/workspace/mixes/protrans/replica/joint_work'; KEEP = '/workspace/mixes/protrans/replica/band_eq/ab_src'
OUT = '/workspace/mixes/deliver/ab/band_eq_1128'; os.makedirs(OUT, exist_ok=True)
off = {r['id']: r for r in json.load(open(f'{J}/measure_dev27_sx_b0.json'))['rows'] if 'error' not in r}
on = {r['id']: r for r in json.load(open(f'{J}/measure_dev27_sx_b1.json'))['rows'] if 'error' not in r}
both = [i for i in off if i in on and off[i]['se'] == on[i]['se'] and not off[i]['hc']['hard_fail'] and not on[i]['hc']['hard_fail']]
src = lambda r: os.path.join(KEEP, os.path.basename(r['ours'])); msrc = lambda r: os.path.join(KEEP, os.path.basename(r['meta']))
both = [i for i in both if os.path.exists(src(off[i])) and os.path.exists(src(on[i]))]
# 3 blends with different learned templates, largest v2 change first (audible difference), ties by id
tmpl = {i: (json.load(open(msrc(on[i])))['trans'][0].get('band_eq') or {}).get('template') for i in both}
picked, seen = [], set()
for i in sorted(both, key=lambda i: (-abs(on[i]['v2'] - off[i]['v2']), i)):
    if tmpl[i] not in seen:
        picked.append(i); seen.add(tmpl[i])
    if len(picked) == 3:
        break
random.seed(20261128); key = {}


def lanes_png(M, path, title):
    t = M['trans'][0]; s, e = t['start_bar'] - 8, t['end_bar'] + 8; bars = np.arange(s, e, 1 / 16)
    fig, ax = plt.subplots(4, 1, figsize=(10, 7), sharex=True)
    for k, lane in enumerate(('gain', 'low', 'mid', 'high')):
        for d, col in ((next(d for d in M['decks'] if d['id'] == t['a']), 'tab:red'), (next(d for d in M['decks'] if d['id'] == t['b']), 'tab:blue')):
            pts = (d.get('auto') or {}).get(lane)
            v = np.ones_like(bars) if not pts else np.interp(bars, [p[0] for p in pts], [p[1] for p in pts])
            v = v * ((bars >= d['start_bar']) & (bars < d['end_bar']))
            ax[k].plot(bars - t['start_bar'], 20 * np.log10(np.maximum(v, 10 ** (-40 / 20))), color=col, label=('outgoing' if col == 'tab:red' else 'incoming'))
        ax[k].set_ylabel(('fader' if lane == 'gain' else lane + ' EQ') + ' dB'); ax[k].set_ylim(-41, 7); ax[k].grid(alpha=.3)
        ax[k].axvspan(0, t['end_bar'] - t['start_bar'], color='0.9', zorder=0)
    ax[0].legend(fontsize=8, loc='lower left'); ax[-1].set_xlabel('bars from blend start (grey = blend)')
    fig.suptitle(title); fig.tight_layout(); fig.savefig(path, dpi=80); plt.close(fig)


for n, i in enumerate(picked, 1):
    arms = [('current', off[i]), ('learned', on[i])]; random.shuffle(arms)
    key[f'pair{n}'] = dict(id=i, A=arms[0][0], B=arms[1][0], template=tmpl[i], v2=dict(current=off[i]['v2'], learned=on[i]['v2']))
    for lab, (arm, r) in zip('AB', arms):
        M = json.load(open(msrc(r))); t = M['trans'][0]; bar = M['bar_sec']
        s0 = M['decks'][0]['start_bar']   # clip time 0 = first deck start in this render
        t0 = max(0.0, (t['start_bar'] - 8 - s0) * bar); dur = (t['end_bar'] - t['start_bar'] + 16) * bar
        base = f'{OUT}/pair{n}_{lab}'
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', f'{t0:.3f}', '-t', f'{dur:.3f}', '-i', src(r), '-af',
                        'afade=t=in:d=0.5,areverse,afade=t=in:d=0.8,areverse', '-b:a', '256k', base + '.mp3'], check=True)
        lanes_png(M, base + '.png', f'pair {n} {lab}: {t["a"]} -> {t["b"]} ({t["end_bar"] - t["start_bar"]:g}-bar blend)')
json.dump(key, open('/workspace/private/band_eq_ab_key_1128.json', 'w'), indent=1)
print('picked', picked); print(sorted(os.listdir(OUT)))

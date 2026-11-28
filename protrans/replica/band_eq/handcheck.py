#!/usr/bin/env python3
"""Hand-check PNGs: per-deck band levels of pro blends with the detected fader cross and band handoffs marked."""
import json, os, sys, random, numpy as np
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
sys.path.insert(0, '/workspace/mixes/src2'); import band_eq as B
OUT = '/workspace/mixes/deliver/research/band_eq_handcheck'; os.makedirs(OUT, exist_ok=True)
F = '/workspace/mixes/protrans/corpus_v2/features'
ids = sys.argv[1:]
if not ids:
    random.seed(7); fs = sorted(os.listdir(F)); random.shuffle(fs); ids = [f[:-5] for f in fs if json.load(open(f'{F}/{f}')).get('deck_levels')][:8]
for i in ids:
    dl = json.load(open(f'{F}/{i}.json'))['deck_levels']; h = B.handoffs(dl); n = dl['n_bars']
    fig, ax = plt.subplots(4, 1, figsize=(11, 9), sharex=True)
    for k, band in enumerate(('all',) + B.BANDS):
        ax[k].plot(np.clip(dl[band]['a'], -60, 15), label='outgoing (A)', color='tab:red'); ax[k].plot(np.clip(dl[band]['b'], -60, 15), label='incoming (B)', color='tab:blue')
        ax[k].set_ylabel(band + ' dB'); ax[k].grid(alpha=.3)
        ax[k].axvline(B.PRE_BARS, color='gray', ls=':', label='listed mix-in')
        key = 'fader_cross' if band == 'all' else f'{band}_swap'
        if h[key] is not None:
            ax[k].axvline(h[key], color='k', lw=2, label=f'detected {key} = bar {h[key]}')
        else:
            ax[k].text(1, -55, f'{key}: not observed (censored)', fontsize=9)
        ax[k].legend(fontsize=7, loc='lower left')
    ax[-1].set_xlabel('clip bar'); fig.suptitle(i, fontsize=10); fig.tight_layout(); fig.savefig(f'{OUT}/{i}.png', dpi=70); plt.close(fig)
    print(i, h)

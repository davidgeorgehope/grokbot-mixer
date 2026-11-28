#!/usr/bin/env python3
"""G1 with the local tempo fit (src/tempo_fit.py) vs the rigid 174 grid, same set. Writes he/g1t_<sid>.json. usage: g1_tempo.py sid"""
import os, sys, json, numpy as np
sid = sys.argv[1]; W = f'/workspace/mixes/he/blind/{sid}.wav'; os.environ.update(MIX_NAME=sid, MIX_WAV=W, MIX_MP3=W)
sys.path.insert(0, '/workspace/mixes/src/tests'); sys.path.insert(0, '/workspace/mixes/src')
import checks as C, deckpair as P, tempo_fit as TF
on, fr = C.onset(); r = TF.g1_series(on, fr, P.beat_phase)
json.dump(dict(sid=sid, **r), open(f'/workspace/mixes/he/g1t_{sid}.json', 'w'))
d = np.array(r['dev']); j = np.array(r['jump'])
print(sid, 'n', r['n'], 'beatless', r['beatless'], 'dev p95 %.1f' % np.percentile(d, 95), 'jump p95 %.1f' % np.percentile(j, 95), 'abs>15: %.3f' % (d > 15).mean(), 'jump>8: %.3f' % (j > 8).mean(), 'tempo', r['tempo'][:3], flush=True)

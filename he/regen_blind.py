#!/usr/bin/env python3
"""Re-create he/blind/<sid>.wav under the SAME ids from the private key (wavs were deleted for disk). usage: regen_blind.py sid [sid...]  (capped at 75 min like the original run)"""
import json, os, subprocess, sys
K = json.load(open('/workspace/private/harness_eval_key.json')); OUT = '/workspace/mixes/he/blind'
SRC_FIX = {'PZ6aQYEIqm0': '/workspace/mixes/mc/ctx/PZ6aQYEIqm0.m4a'}
for sid in sys.argv[1:]:
    k = K[sid]; p = k['src']
    for v, f in SRC_FIX.items():
        if v in p: p = f
    if not os.path.exists(p): print('MISSING', sid); continue
    w = f'{OUT}/{sid}.wav'
    if os.path.exists(w): continue
    cmd = ['ffmpeg', '-v', 'error', '-y'] + (['-ss', str(k['skip'])] if k['skip'] else []) + ['-i', p, '-t', '4500', '-map_metadata', '-1', '-ac', '2', '-ar', '44100', '-c:a', 'pcm_s16le', w]
    subprocess.run(cmd, check=True); print('ok', sid, flush=True)

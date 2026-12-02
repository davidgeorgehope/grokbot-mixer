#!/usr/bin/env python3
"""Fallback B clip when no plan is accepted/rendered: dry-render ONLY the Deeper>Sweet Lies blend of a plan (blend_gate.render_clip, gain 9.0,
same chain as the gate) and write /workspace/mixes/src2/ab_deeper_clip.mp3 + _meta.json. usage: ab_clip_dry.py <plan.json>"""
import json, os, sys
sys.path.insert(0, '/workspace/mixes/src2'); os.chdir('/workspace/mixes/src2')
import blend_gate as BG
plan = json.load(open(sys.argv[1]))
M = BG.dry_meta(os.path.abspath(sys.argv[1]), 'abdeeper')
i = [k for k, t in enumerate(M['trans']) if t['a'] == 'F1NCnCxyhqc' and t['b'] == 'OYzCe1T_Gpg'][0]
cm, secs = BG.render_clip(M, i, 9.0, os.environ.get('NUDGE', 'nudge08_r9c.json'), 'ab_deeper_clip')
print('rendered blend', i, 'in', round(secs), 's; clip trans', {k: cm['trans'][0][k] for k in ('start_bar', 'swap_bar', 'end_bar')}, 'bar_sec', cm.get('bar_sec'))

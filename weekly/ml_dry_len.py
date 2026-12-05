#!/usr/bin/env python3
"""usage (via run_env.sh, cwd src2): ml_dry_len.py <plan.json> <out.json>  -> {"len_min": .., "tracks": ..} from mix_simple --dry (blend_gate.dry_meta),
with the joint-plan env (JOINT_PICKER as shipped) so an ML plan's injected windows are what is measured."""
import json, os, sys
sys.path.insert(0, '/workspace/mixes/src2'); os.chdir('/workspace/mixes/src2')
import joint_plan as JPL
JPL._setup()
import blend_gate as BG
M = BG.dry_meta(sys.argv[1], 'mllen')
json.dump(dict(len_min=round(M['len_sec'] / 60, 3), tracks=len(M['plan'])), open(sys.argv[2], 'w')); print('len_min', round(M['len_sec'] / 60, 2), 'tracks', len(M['plan']))

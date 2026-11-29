#!/usr/bin/env python3
"""32-bar check (2026-11-29): the listener preferred 32-bar blends in 3/4 Mix 11 blind pairs, and 16-bar blends cap the learned outgoing
cut at ~6 bars after the cross (pros: 14). Same 27 dev placements as measure_dev27_sx_b0 (same outgoing end bar and cue), blend
stretched to 32 bars, rendered with the current EQ and with BAND_EQ. Writes joint_work/measure_dev27_x32_{off,on}.json."""
import json, os, sys
sys.path[:0] = ['/workspace/mixes/protrans/replica', '/workspace/mixes/protrans']
import measure_sx_1128 as SX          # installs the RIDEGATE_WIN / BAND_EQ_PICK render wrapper
M = SX.M; OUT = '/workspace/mixes/protrans/replica/joint_work'; M.W = OUT
b0 = json.load(open(f'{OUT}/measure_dev27_sx_b0.json'))['picks']
picks = {}
for i, p in b0.items():
    if 'error' in p:
        continue
    w = list(p['win']); assert w[0] == 'n', w
    w[4] = 32; picks[i] = dict(fam=p['fam'], win=w, rg=None)
pairs = [p for p in M.DEV_PAIRS if p['id'] in picks]
PK = '/workspace/mixes/protrans/replica/band_eq/'
ARMS = {'x32off': {}, 'x32on': {'BAND_EQ': 1},                                    # 2026-11-29 01:00 run (v3 pack)
        'z32off': {}, 'z32v3': {'BAND_EQ': 1, 'BAND_EQ_PACK': PK + 'pack'},        # 2026-11-29 08:00 rerun, same code for all three
        'z32v4': {'BAND_EQ': 1, 'BAND_EQ_PACK': PK + 'pack_v4'}}
for name in (sys.argv[1:] or ['x32off', 'x32on']):
    delta = ARMS[name]
    summ, rows = M.run_arm(name, delta, pairs, picks)
    json.dump(dict(picks=picks, summary=summ, rows=rows), open(f'{OUT}/measure_dev27_{name}.json', 'w'), indent=1, default=str)
    os.system(f'mkdir -p /workspace/mixes/protrans/replica/band_eq/ab_src && cp /tmp/protrans_bench/n28{name[:6]}_* /workspace/mixes/protrans/replica/band_eq/ab_src/ 2>/dev/null')

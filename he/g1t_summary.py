#!/usr/bin/env python3
"""Pooled G1 / grid numbers for the pro sets with the local tempo fit (g1t_<sid>.json) next to the rigid-174 numbers (g1_summary.json). Pro/ours labels stay private; prints/saves pooled pro only."""
import json, glob, numpy as np
R = '/workspace/mixes/he'; key = json.load(open('/workspace/private/harness_eval_key.json'))
D = {}; 
for f in sorted(glob.glob(f'{R}/g1t_set_*.json')):
    j = json.load(open(f)); 
    if key[j['sid']]['kind'] == 'pro': D[j['sid']] = j
dev = np.concatenate([np.array(j['dev']) for j in D.values()]); jmp = np.concatenate([np.array(j['jump']) for j in D.values()])
old = json.load(open(f'{R}/g1_summary.json'))
S = dict(n_pro_sets=len(D), windows=int(len(dev)), tempo_fit=dict(abs_gt15=round(float((dev > 15).mean()), 4), jump_gt8=round(float((jmp > 8).mean()), 4), grid_gt10=round(float((dev > 10).mean()), 4),
         dev_p95=round(float(np.percentile(dev, 95, method='higher')), 1), jump_p95=round(float(np.percentile(jmp, 95, method='higher')), 1), dev_p99=round(float(np.percentile(dev, 99, method='higher')), 1), jump_p99=round(float(np.percentile(jmp, 99, method='higher')), 1)),
         per_set_jump_gt8=sorted(round(float((np.array(j['jump']) > 8).mean()), 3) for j in D.values()), rigid_174=old['pro_all'], rigid_174_stable_sets=old['pro_stable_grid'])
json.dump(S, open(f'{R}/g1t_summary.json', 'w'), indent=1); print(json.dumps(S, indent=1))

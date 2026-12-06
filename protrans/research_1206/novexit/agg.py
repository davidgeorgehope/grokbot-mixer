"""Aggregate arms x seeds; paired per-pair deltas (nov - base) averaged over seeds, mix-grouped bootstrap."""
import json, glob, os, sys, collections, numpy as np
sys.path.insert(0, '/workspace/mixes/protrans/replica'); import picker_1119 as P
SEEDS = [20261119, 1, 2, 3, 4]; ARMS = ['base', 'nov', 'novc']; MODELS = ['model_nostyle_gated', 'model_nostyle_plain', 'model_style_gated', 'model_style_plain']
out = {}
for SET in ('cv', 'protrans'):
    R = {(a, s): json.load(open(f'results/{a}_{s}_{SET}.json')) for a in ARMS for s in SEEDS if os.path.exists(f'results/{a}_{s}_{SET}.json')}
    if not R: continue
    o = out[SET] = {'n_seeds': {a: sum(1 for (aa, s) in R if aa == a) for a in ARMS}}
    for m in MODELS + ['default']:
        for a in ARMS:
            L = [R[(a, s)]['results'][m] for s in SEEDS if (a, s) in R]
            if L: o[f'{m}|{a}'] = {k: [round(float(np.mean([x[k] for x in L])), 3), round(float(np.std([x[k] for x in L])), 3)] for k in ('exit_mean', 'exit_median', 'exit_hit8', 'exit_hit16', 'exit_acc_hit8', 'cue_mean', 'exit_cue_mean')}
    # paired per-pair exit error, mean over seeds, CV per_pair only stores style_gated; recompute from deltas reported per seed instead
    for m in MODELS:
        for a in ('nov', 'novc'):
            d = [R[(a, s)]['results'][m]['exit_mean'] - R[('base', s)]['results'][m]['exit_mean'] for s in SEEDS if (a, s) in R and ('base', s) in R]
            h = [R[(a, s)]['results'][m]['exit_hit8'] - R[('base', s)]['results'][m]['exit_hit8'] for s in SEEDS if (a, s) in R and ('base', s) in R]
            if d: o[f'delta_exit_mean|{m}|{a}-base'] = dict(per_seed=[round(x, 2) for x in d], mean=round(float(np.mean(d)), 2), all_seeds_better=all(x < 0 for x in d)); o[f'delta_exit_hit8|{m}|{a}-base'] = dict(per_seed=[round(x, 3) for x in h], mean=round(float(np.mean(h)), 3))
json.dump(out, open('results/agg.json', 'w'), indent=1)
for SET, o in out.items():
    print('==', SET, o['n_seeds'])
    for k, v in o.items():
        if k != 'n_seeds': print(f'{k:55s} {v}')

import json, glob, numpy as np, sys
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
from scipy.stats import spearmanr, pearsonr
O = 'out/'; res = {}
p1 = json.load(open(O + 'p1_baseline_curves.json')); G = np.array(p1['grid'])
def agg(kind, key): 
    a = np.array([r[key] for r in p1['runs'] if r['kind'] == kind]); return a.mean(0), a.std(0) / np.sqrt(len(a)), a
fig, ax = plt.subplots(2, 3, figsize=(17, 9)); ax = ax.ravel()
# (a) baseline loss 1-ndcg@5
for kind, col in (('mix', 'C0'), ('dj', 'C3')):
    for split, ls in (('train', '--'), ('val', '-')):
        m, se, a = agg(kind, f'{split}_ndcg5'); ax[0].plot(G, 1 - m, ls, color=col, label=f'{split} ({kind}-held-out folds)'); 
        if split == 'val': ax[0].fill_between(G, 1 - m - se, 1 - m + se, color=col, alpha=.15)
ax[0].set_xscale('log'); ax[0].set_title('Baseline LambdaMART: loss = 1 - NDCG@5 vs trees'); ax[0].set_xlabel('boosting iterations'); ax[0].legend(fontsize=7)
# (b) val d_place
for kind, col in (('mix', 'C0'), ('dj', 'C3')):
    m, se, a = agg(kind, 'val_dplace'); ax[1].plot(G, m, color=col, label=f'val d_place ({kind})'); ax[1].fill_between(G, m - se, m + se, color=col, alpha=.15)
    m, se, a = agg(kind, 'train_dplace'); ax[1].plot(G, m, '--', color=col, label=f'train d_place ({kind})')
ax[1].set_xscale('log'); ax[1].set_title("Baseline: task loss (grader's placement distance) vs trees"); ax[1].set_xlabel('boosting iterations'); ax[1].legend(fontsize=7)
fn = sorted(glob.glob(O + 'p2_tt_curves_f*.json'))
if fn:
    p2 = json.load(open(fn[0]))
    for r in p2['runs']:
        if r['E'] in (80, 400):
            e = [x['ep'] for x in r['log']]; l = f"E={r['E']} {r['schedule']}"
            ax[2].plot(e, [x['train_ce'] for x in r['log']], '--', label='train ' + l); ax[2].plot(e, [x['val_ce'] for x in r['log']], '-', label='val ' + l)
            ax[3].plot(e, [x['val_dplace'] for x in r['log']], label='val d_place ' + l)
    ax[2].set_title('Two-tower (I025): train/val cross-entropy per epoch (fold 0)'); ax[2].set_xlabel('epoch'); ax[2].legend(fontsize=7)
    ax[3].set_title('Two-tower: val d_place per epoch (fold 0)'); ax[3].set_xlabel('epoch'); ax[3].legend(fontsize=7)
# (e) grader score vs budget
if glob.glob(O + 'p3_base.json'):
    p3 = json.load(open(O + 'p3_base.json')); ns = sorted({r['n'] for r in p3['rows']})
    M = np.array([[np.mean([r['sim'] for r in p3['rows'] if r['n'] == n and r['seed'] == s]) for n in ns] for s in sorted({r['seed'] for r in p3['rows']})])
    for row in M: ax[4].plot(ns, row, alpha=.4)
    ax[4].plot(ns, M.mean(0), 'k-o', label='mean over seeds'); ax[4].set_xscale('log'); ax[4].set_title('Grader score (heldout, locked) vs trees - baseline'); ax[4].set_xlabel('boosting iterations'); ax[4].legend(fontsize=7)
if glob.glob(O + 'p3_tt.json'):
    p3t = json.load(open(O + 'p3_tt.json')); es = sorted({r['nn_epochs'] for r in p3t['rows']})
    for s in sorted({r['seed'] for r in p3t['rows']}): ax[5].plot(es, [np.mean([r['sim'] for r in p3t['rows'] if r['nn_epochs'] == e and r['seed'] == s]) for e in es], '-o', alpha=.6, label=f'seed {s}')
    ax[5].set_title('Grader score vs NN epochs - two-tower (0 = LGB only control)'); ax[5].set_xlabel('NN epochs'); ax[5].legend(fontsize=7)
plt.tight_layout(); plt.savefig('loss_curves.png', dpi=110); print('saved')

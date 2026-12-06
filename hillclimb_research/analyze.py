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
# (e) grader score vs budget (baseline, k=8 ensembles to 1200 trees + k=32 seed 1 to 400)
ks=sorted(glob.glob(O+'p3_base_k8_s*.json')); K8=[json.load(open(f))['rows'] for f in ks]
ns=sorted({r['n'] for r in K8[0]})
for rows in K8:
    ax[4].plot(ns,[np.mean([r['sim'] for r in rows if r['n']==n]) for n in ns],alpha=.5,label='k=8 seed %d'%rows[0]['seed'])
m8=np.array([[np.mean([r['sim'] for r in rows if r['n']==n]) for n in ns] for rows in K8]).mean(0); ax[4].plot(ns,m8,'k-o',label='k=8 mean of seeds')
k32=json.load(open(O+'p3_base_k32_seed1.json'))['rows']; ax[4].plot([r['n'] for r in k32],[r['sim'] for r in k32],'g--s',label='k=32 seed 1 (the real baseline k)')
for n,l in ((150,'baseline nest=150'),):
    ax[4].axvline(n,color='r',ls=':'); 
ax[4].set_xscale('log'); ax[4].set_title('Grader score (locked, heldout) vs trees - baseline'); ax[4].set_xlabel('boosting iterations'); ax[4].legend(fontsize=7)
tf=O+'p3_tt.json'
if glob.glob(tf):
    p3t=json.load(open(tf)); es=sorted({r['nn_epochs'] for r in p3t['rows']})
    for sd in sorted({r['seed'] for r in p3t['rows']}):
        rr=[r for r in p3t['rows'] if r['seed']==sd]; ax[5].plot([r['nn_epochs'] for r in rr],[r['sim'] for r in rr],'-o',label=f'seed {sd}')
    ax[5].axhline(np.mean([r['sim'] for r in p3t['rows'] if r['nn_epochs']==0]),color='gray',ls=':',label='LGB-only control (epochs=0)')
    ax[5].set_title('Grader score vs NN epochs - two-tower (I025)'); ax[5].set_xlabel('NN epochs (0 = no NN)'); ax[5].set_xscale('symlog',linthresh=10); ax[5].set_xlim(-1,400); ax[5].legend(fontsize=7)
# numbers
nd=np.array(p1['grid']); res={}
mixr=[r for r in p1['runs'] if r['kind']=='mix']; djr=[r for r in p1['runs'] if r['kind']=='dj']
grid=list(nd)
vn=lambda rs,key: np.array([np.mean([r[key][grid.index(n)] for r in rs]) for n in ns if n in grid])
nsv=[n for n in ns if n in grid]
sim=np.array([m8[ns.index(n)] for n in nsv]); place=np.array([np.mean([r['place'] for rows in K8 for r in rows if r['n']==n]) for n in nsv])
for nm,rs in (('mix-held-out',mixr),('dj-held-out',djr)):
    for key in ('val_ndcg5','val_dplace'):
        v=vn(rs,key); res[f'{nm}:{key} vs grader sim spearman']=float(spearmanr(v,sim)[0]); res[f'{nm}:{key} vs grader place spearman']=float(spearmanr(v,place)[0])
print(json.dumps(res,indent=1))
print('n grid',nsv); print('sim mean',np.round(sim,3)); print('place',np.round(place,3))
for nm,rs in (('mix',mixr),('dj',djr)): print(nm,'val_ndcg5',np.round(vn(rs,'val_ndcg5'),4),'val_dplace',np.round(vn(rs,'val_dplace'),3))
json.dump(dict(corr=res,ns=ns,sim_k8_mean=list(m8),place=list(place)),open(O+'analysis.json','w'))
plt.tight_layout(); plt.savefig('loss_curves.png', dpi=110); print('saved')

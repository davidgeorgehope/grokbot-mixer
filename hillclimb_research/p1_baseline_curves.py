"""Baseline placement model (LambdaMART, base cfg): train + val loss per boosting iteration on TRAIN-split-only folds.
val = whole mixes (or whole DJs) held out of the train split; the grader's held-out pairs are never touched."""
import hashlib, lightgbm as lgb
from common import *
NEST = 500; MEMBERS = 3; K = 5; GRID = sorted(set([1,2,3,5,8,12,16,20,25,30,40,50,60,75,90,110,130,150,175,200,250,300,350,400,450,500]))
c = {'colsample': 0.7, 'dj_pow': 0.5, 'l2': 5.0, 'leaves': 7, 'len_bal': 1, 'len_w': 4.0, 'lr': 0.05, 'mcs': 100, 'subsample': 0.7}
D, Xtr, y3, grp, gw, info, mixes = load_train(); meta = D['meta']; tr = D['tr']
y, w = labels_weights(y3, grp, gw, info, c); off = np.concatenate([[0], np.cumsum(grp)])
G = len(grp)
def folds(kind):
    keys = mixes if kind == 'mix' else info['dj']
    ukeys = sorted(set(keys), key=lambda s: hashlib.md5(s.encode()).hexdigest())
    if kind == 'dj':   # give the dominant DJ its own fold so every fold is a genuinely unseen-DJ test
        big = max(set(keys), key=keys.count); rest = [k for k in ukeys if k != big]; assign = {big: 0}
        for i, k in enumerate(rest): assign[k] = 1 + i % (K - 1)
    else: assign = {k: i % K for i, k in enumerate(ukeys)}
    return np.array([assign[k] for k in keys])
def dplace(gi, scores):
    g = tr[gi]; j = int(np.argmax(scores)); return grader.d_place(meta[g], j)
out = {'cfg': c, 'grid': GRID, 'nest': NEST, 'members': MEMBERS, 'runs': []}
for kind in ('mix', 'dj'):
    fa = folds(kind)
    for f in range(K):
        va = np.where(fa == f)[0]; ta = np.where(fa != f)[0]
        ta = ta[w[ta] > 0]
        if len(va) == 0: continue
        rmask = lambda gs: np.concatenate([np.arange(off[g], off[g + 1]) for g in gs])
        Xt, yt, Xv, yv = Xtr[rmask(ta)], y[rmask(ta)], Xtr[rmask(va)], y[rmask(va)]
        wt = np.repeat(w[ta], grp[ta]); mem = []; ev = []; cpu = []
        for m in range(MEMBERS):
            t0 = time.process_time(); wl = time.time()
            r = lgb.LGBMRanker(objective='lambdarank', n_estimators=NEST, num_leaves=c['leaves'], learning_rate=c['lr'], min_child_samples=c['mcs'], reg_lambda=c['l2'],
                               subsample=c['subsample'], subsample_freq=1, colsample_bytree=c['colsample'], random_state=1000 + m, verbose=-1, n_jobs=2, label_gain=list(range(32)))
            r.fit(Xt, yt, group=grp[ta], sample_weight=wt, eval_set=[(Xt, yt), (Xv, yv)], eval_group=[grp[ta], grp[va]], eval_at=[1, 5])
            cpu.append(time.process_time() - t0); mem.append(r.booster_); ev.append(r.evals_result_)
        tr_n1 = np.mean([[e['training']['ndcg@1'][i - 1] for i in GRID] for e in ev], 0); tr_n5 = np.mean([[e['training']['ndcg@5'][i - 1] for i in GRID] for e in ev], 0)
        va_n1 = np.mean([[e['valid_1']['ndcg@1'][i - 1] for i in GRID] for e in ev], 0); va_n5 = np.mean([[e['valid_1']['ndcg@5'][i - 1] for i in GRID] for e in ev], 0)
        vd = []; td = []
        for i in GRID:
            sc = lambda Xg: np.mean([b.predict(Xg, num_iteration=i, num_threads=2) for b in mem], 0)
            vd.append(float(np.mean([dplace(gi, sc(Xtr[off[gi]:off[gi + 1]])) for gi in va])))
            td.append(float(np.mean([dplace(gi, sc(Xtr[off[gi]:off[gi + 1]])) for gi in ta[::4]])))
        out['runs'].append(dict(kind=kind, fold=f, n_val=len(va), n_train=len(ta), cpu_per_member_s=float(np.mean(cpu)),
                                train_ndcg1=tr_n1.tolist(), train_ndcg5=tr_n5.tolist(), val_ndcg1=va_n1.tolist(), val_ndcg5=va_n5.tolist(), val_dplace=vd, train_dplace=td))
        print(kind, f, len(va), 'cpu/member', round(float(np.mean(cpu)), 1), 'val ndcg5@[10..]', [round(v, 4) for v in va_n5[::4]], 'val dplace', [round(v, 3) for v in vd[::4]], flush=True)
        json.dump(out, open('out/p1_baseline_curves.json', 'w'))

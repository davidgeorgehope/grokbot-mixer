"""Two-tower NN (I025, snapshot 49fe992a0b) with train + val loss per epoch on TRAIN-split-only folds.
Loss = the candidate's own objective: weighted group-softmax cross-entropy vs softmax(y/tau). Same preprocessing/partition/init/optimizer as
train_lib/rank.py::_fit_one_two_tower, instrumented. val = whole mixes held out of the train split (grader eval pairs never touched)."""
import hashlib
from common import *
sys.path.insert(0, '/workspace/mixes/hillclimb_research/tt')
from train_lib import rank as R
K = 5; FOLDS = [int(a) for a in sys.argv[1].split(',')] if len(sys.argv) > 1 else [0, 1]
c = {'dj_pow': 0.5, 'len_bal': 1, 'len_w': 4.0}
cfg = {'nn_tau': 3.0, 'nn_h': 32, 'nn_d': 16, 'nn_lr': 0.015}
D, Xtr, y3, grp, gw, info, mixes = load_train(); meta = D['meta']; tr = D['tr']
y, w = labels_weights(y3, grp, gw, info, c); off = np.concatenate([[0], np.cumsum(grp)])
ukeys = sorted(set(mixes), key=lambda s: hashlib.md5(s.encode()).hexdigest()); assign = {k: i % K for i, k in enumerate(ukeys)}; fa = np.array([assign[k] for k in mixes])
rows = lambda gs: np.concatenate([np.arange(off[g], off[g + 1]) for g in gs])
def starts_of(g):
    s = np.zeros(len(g), dtype=np.int64); s[1:] = np.cumsum(g[:-1]); return s
def ce(s, p_tgt, starts, grp_, gw_):
    q = R._group_softmax(s, starts, grp_); per = -np.add.reduceat(p_tgt * np.log(q + 1e-12), starts)
    return float((per * gw_).sum() / gw_.sum())
def run(Xa_tr, Xb_tr, Xall, ys, grp_s, gw_s, val, E, schedule, seed, log_every):
    rng = np.random.default_rng(seed); starts = starts_of(grp_s); tau = cfg['nn_tau']
    p_tgt = R._group_softmax(ys / tau, starts, grp_s).astype(np.float32); w_row = np.repeat(gw_s / gw_s.sum(), grp_s).astype(np.float32)
    Da, Db, Dd = Xa_tr.shape[1], Xb_tr.shape[1], Xall.shape[1]; H, d = cfg['nn_h'], cfg['nn_d']; scale = np.float32(1 / np.sqrt(d))
    P = {'Wa1': (rng.standard_normal((Da, H)) * np.sqrt(2 / Da)).astype(np.float32), 'ba1': np.zeros(H, np.float32), 'Wa2': (rng.standard_normal((H, d)) * np.sqrt(1 / H)).astype(np.float32), 'ba2': np.zeros(d, np.float32),
         'Wb1': (rng.standard_normal((Db, H)) * np.sqrt(2 / Db)).astype(np.float32), 'bb1': np.zeros(H, np.float32), 'Wb2': (rng.standard_normal((H, d)) * np.sqrt(1 / H)).astype(np.float32), 'bb2': np.zeros(d, np.float32),
         'wu': np.zeros(d, np.float32), 'wv': np.zeros(d, np.float32), 'wlin': np.zeros(Dd, np.float32)}
    m_ = {k: np.zeros_like(v) for k, v in P.items()}; v_ = {k: np.zeros_like(v) for k, v in P.items()}
    wd = 1e-3; b1, b2, eps = 0.9, 0.999, 1e-8; lr0 = cfg['nn_lr']; log = []; cpu = 0.0
    def fwd(Xa, Xb, Xl):
        za1 = Xa @ P['Wa1'] + P['ba1']; sa1 = 1 / (1 + np.exp(-np.clip(za1, -15, 15))); ha1 = za1 * sa1; u = ha1 @ P['Wa2'] + P['ba2']
        zb1 = Xb @ P['Wb1'] + P['bb1']; sb1 = 1 / (1 + np.exp(-np.clip(zb1, -15, 15))); hb1 = zb1 * sb1; v = hb1 @ P['Wb2'] + P['bb2']
        return za1, sa1, ha1, u, zb1, sb1, hb1, v, np.sum(u * v, 1) * scale + u @ P['wu'] + v @ P['wv'] + Xl @ P['wlin']
    for ep in range(1, E + 1):
        t0 = time.process_time()
        za1, sa1, ha1, u, zb1, sb1, hb1, v, s = fwd(Xa_tr, Xb_tr, Xall)
        q = R._group_softmax(s, starts, grp_s); ds = w_row * (q - p_tgt)
        g = {'wlin': Xall.T @ ds, 'wu': u.T @ ds, 'wv': v.T @ ds}
        du = (ds[:, None] * v) * scale + ds[:, None] * P['wu'][None]; dv = (ds[:, None] * u) * scale + ds[:, None] * P['wv'][None]
        g['Wa2'] = ha1.T @ du; g['ba2'] = du.sum(0); dza1 = (du @ P['Wa2'].T) * (sa1 * (1 + za1 * (1 - sa1))); g['Wa1'] = Xa_tr.T @ dza1; g['ba1'] = dza1.sum(0)
        g['Wb2'] = hb1.T @ dv; g['bb2'] = dv.sum(0); dzb1 = (dv @ P['Wb2'].T) * (sb1 * (1 + zb1 * (1 - sb1))); g['Wb1'] = Xb_tr.T @ dzb1; g['bb1'] = dzb1.sum(0)
        lr = lr0 * (0.1 + 0.9 * 0.5 * (1 + np.cos(np.pi * (ep - 1) / max(E, 1)))) if schedule == 'cosine' else lr0
        bc1, bc2 = 1 - b1 ** ep, 1 - b2 ** ep
        for k, p in P.items():
            if k[0] in 'Ww': p -= lr * wd * p
            m_[k] = b1 * m_[k] + (1 - b1) * g[k]; v_[k] = b2 * v_[k] + (1 - b2) * g[k] ** 2; p -= lr * (m_[k] / bc1) / (np.sqrt(v_[k] / bc2) + eps)
        cpu += time.process_time() - t0
        if ep % log_every == 0 or ep == 1 or ep == E:
            s_tr = fwd(Xa_tr, Xb_tr, Xall)[-1]; row = dict(ep=ep, cpu=cpu, train_ce=ce(s_tr, p_tgt, starts, grp_s, gw_s))
            Xva, Xvb, Xvl, pv, sv, gv, gwv, vgroups = val; s_v = fwd(Xva, Xvb, Xvl)[-1]; row['val_ce'] = ce(s_v, pv, sv, gv, gwv)
            row['val_dplace'] = float(np.mean([grader.d_place(meta[tr[gi]], int(np.argmax(s_v[a:b]))) for gi, a, b in zip(vgroups, sv, sv + gv)])); log.append(row)
    return log
out = {'cfg': cfg, 'runs': []}
for f in FOLDS:
    va = np.where(fa == f)[0]; ta = np.where((fa != f) & (w > 0))[0]
    Xt = Xtr[rows(ta)]; med = np.nanmedian(Xt, 0); med = np.where(np.isfinite(med), med, 0.0)
    imp = lambda X: np.where(np.isfinite(X), X, med[None]); Xi = imp(Xt); mu, sd = Xi.mean(0), Xi.std(0) + 1e-6
    std = lambda X: np.clip((imp(X) - mu) / sd, -5, 5).astype(np.float32)
    Xs = std(Xt); ia, ib = R._partition_towers(Xs, y3[rows(ta)], grp[ta])
    rng = np.random.default_rng(100 + f); sub = np.sort(rng.choice(len(ta), size=int(0.8 * len(ta)), replace=False)); tb = ta[sub]   # same 80% bagging as the candidate
    Xb_all = std(Xtr[rows(tb)]); ys = y[rows(tb)].astype(np.float32); grp_s = grp[tb]; gw_s = w[tb].astype(np.float32)
    Xv = std(Xtr[rows(va)]); gv = grp[va]; sv = starts_of(gv); yv = y[rows(va)].astype(np.float32); pv = R._group_softmax(yv / cfg['nn_tau'], sv, gv).astype(np.float32)
    val = (Xv[:, ia], Xv[:, ib], Xv, pv, sv, gv, w[va].astype(np.float32), va)
    for (E, sched) in [(20, 'cosine'), (40, 'cosine'), (80, 'cosine'), (160, 'cosine'), (320, 'cosine'), (400, 'const')]:
        log = run(Xb_all[:, ia], Xb_all[:, ib], Xb_all, ys, grp_s, gw_s, val, E, sched, 7 + f, max(1, E // 40))
        out['runs'].append(dict(fold=f, E=E, schedule=sched, log=log)); print('fold', f, E, sched, 'cpu', round(log[-1]['cpu'], 1), 'val_ce', round(log[-1]['val_ce'], 4), 'min', round(min(r['val_ce'] for r in log), 4), 'dplace', round(log[-1]['val_dplace'], 3), flush=True)
        json.dump(out, open(f'out/p2_tt_curves_f{"_".join(map(str, FOLDS))}.json', 'w'))

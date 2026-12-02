"""n1202 priority (c): does a DJ-style history input help the joint (exit, cue, length) picker?
Arms (same 11-28 joint export, v24lb training recipe: JOINT_LEN_BAL=1 JOINT_DJ_BAL=1, leaves 7, 150 trees, LEN_W 4; K seeds):
  base   : the joint features only.
  hist   : + 8 per-group 'history' columns computed ONLY from EARLIER transitions of the same mix (strict idx order):
           n_prev (cap 12), share of 8/16/32-bar blends, share of mid-track leaves (>16 bars left after the blend), share drop>drop,
           mean cue position (cue / n_bars_b), previous blend length. Training uses the pro's earlier decisions.
  Test modes for hist: POP = constant DJ-balanced training-mean history (neutral style dial, no feedback); TF  = the pro's earlier decisions in the test mix (diagnostic: a style input taken from the real DJ; cannot count
                             as a deployable win), SELF = the model's OWN earlier picks in the test mix, fed sequentially (deployable).
Dev: 5-fold grouped-by-DJ CV (folds as joint_picker.cv). fresh100 / official-33: models trained on all dev. Errors vs pro with boundary
tolerance (picker_1119.acc_err). CI: paired bootstrap over whole mixes (4000, seed 20261202). No locked-holdout row is ever read."""
import json, os, sys, collections, shutil, time
import numpy as np
H = '/workspace/mixes/protrans/replica'; sys.path[:0] = [H, os.path.dirname(H), os.path.join(H, 'prefs_1127')]
os.environ.setdefault('JOINT_LEN_BAL', '1'); os.environ.setdefault('JOINT_DJ_BAL', '1'); os.environ.setdefault('JOINT_LEAVES', '7')
os.environ.setdefault('JOINT_NEST', '150'); os.environ.setdefault('JOINT_LEN_W', '4')
import joint_picker as J, picker_1119 as P, census as C, ridegate_live as R
OUT = os.path.join(H, 'nightly_1202_work', 'jhist'); SRC = os.path.join(H, 'joint_work')
K = int(os.environ.get('HK', 8)); NH = 8
B3 = lambda x: 8 if x <= 11 else 16 if x <= 23 else 32
def hist_feats(prev):
    """prev = list of (out0, in0, X, sa, sb) for earlier transitions, oldest first"""
    if not prev: return [0] + [np.nan] * (NH - 1)
    L = [B3(p[2]) for p in prev]; n = len(prev)
    left = [p[3]['n_bars'] - (p[0] + p[2]) > 16 for p in prev]
    dd = [C.style(p[3], p[4], p[0], p[1], p[2]) == 'drop>drop' for p in prev]
    cr = [p[1] / max(1, p[4]['n_bars']) for p in prev]
    return [min(n, 12), L.count(8) / n, L.count(16) / n, L.count(32) / n, float(np.mean(left)), float(np.mean(dd)), float(np.mean(cr)), float(prev[-1][2])]
def pro_tuple(r):
    ov = float(r.get('pro_ov') or 16); return (int(round(r['pro_out'])) - 1, int(round(r['pro_in'])) - 1, int(round(ov)), r['sa'], r['sb'])
def win_tuple(r, w): return (int(w[1]) - int(w[4]), int(w[3]), int(w[4]), r['sa'], r['sb'])
def err(r, w):
    X = int(w[4]); ex, cu = int(w[1]) - X + 1, int(w[3]) + 1
    e = P.acc_err(ex, r['pro_out'], P.bnd_a(r['sa'])); c = P.acc_err(cu, r['pro_in'], P.bnd_b(r['sb']))
    return e, c, int(B3(X) == B3(float(r.get('pro_ov') or 16)))
def boot(d, g, n=4000):
    d = np.asarray(d, float); g = np.asarray(g); ug = sorted(set(g)); rng = np.random.RandomState(20261202); idx = {u: np.where(g == u)[0] for u in ug}
    bs = [d[np.concatenate([idx[u] for u in rng.choice(ug, len(ug))])].mean() for _ in range(n)]
    return [round(float(d.mean()), 2), round(float(np.percentile(bs, 2.5)), 2), round(float(np.percentile(bs, 97.5)), 2)]
def main():
    t0 = time.time(); os.makedirs(OUT, exist_ok=True)
    meta = json.load(open(os.path.join(SRC, 'meta.json'))); z0 = np.load(os.path.join(SRC, 'feats.npz'))
    rows = {r['id']: r for r in R.load_all_built() if r['set'] in ('dev', 'fresh', 'protrans')}
    grp = z0['grp']; off = np.concatenate([[0], np.cumsum(grp)]); sets = z0['sets']
    # mix order (strict): earlier = same mix, smaller idx, same set
    bymix = collections.defaultdict(list)
    for g, m in enumerate(meta):
        if m['set'] in ('dev', 'fresh', 'protrans') and m['id'] in rows: r = rows[m['id']]; bymix[(m['set'], r['mix'])].append((int(r['idx']), g))
    for k in bymix: bymix[k].sort()
    earlier = {}
    for k, lst in bymix.items():
        for j, (_, g) in enumerate(lst): earlier[g] = [gg for _, gg in lst[:j]]
    HF = np.full((len(meta), NH), np.nan, np.float32)
    for g, m in enumerate(meta):
        if g in earlier: HF[g] = hist_feats([pro_tuple(rows[meta[e]['id']]) for e in earlier[g]])
        else: HF[g] = [0] + [np.nan] * (NH - 1)
    # hist export dir (same labels / groups / weights; X + 8 group-constant columns)
    HD = os.path.join(OUT, 'src_hist')
    if not os.path.exists(os.path.join(HD, 'X32.npy')):
        os.makedirs(HD, exist_ok=True)
        np.savez(os.path.join(HD, 'feats.npz'), **{k: z0[k] for k in z0.files if k != 'X'})
        shutil.copy(os.path.join(SRC, 'meta.json'), HD)
        X0 = np.load(os.path.join(SRC, 'X32.npy'), mmap_mode='r')
        np.save(os.path.join(HD, 'X32.npy'), np.hstack([np.asarray(X0), np.repeat(HF, grp, axis=0)]).astype(np.float32))
    BD = os.path.join(OUT, 'src_base')
    if not os.path.exists(os.path.join(BD, 'X32.npy')):
        os.makedirs(BD, exist_ok=True)
        np.savez(os.path.join(BD, 'feats.npz'), **{k: z0[k] for k in z0.files if k != 'X'}); shutil.copy(os.path.join(SRC, 'meta.json'), BD)
        os.symlink(os.path.join(SRC, 'X32.npy'), os.path.join(BD, 'X32.npy'))
    print('export ok', round(time.time() - t0), 's', flush=True)
    djs = z0['djs']; dev = [g for g in range(len(meta)) if sets[g] == 'dev']
    udj = sorted({djs[g] for g in dev}); rng = np.random.RandomState(7); rng.shuffle(udj); fold_of = {d: i % 5 for i, d in enumerate(udj)}
    prefs = [g for g in range(len(meta)) if sets[g] == 'pref']
    Xb = np.load(os.path.join(BD, 'X32.npy'), mmap_mode='r'); Xh = np.load(os.path.join(HD, 'X32.npy'), mmap_mode='r')
    picks = {a: {} for a in ('base', 'hist_tf', 'hist_self', 'hist_pop')}; margin = {a: {} for a in picks}
    def score_seq(ms_h, gs):
        """SELF mode: walk each mix in order, feed the model's own earlier picks"""
        own = {}
        for g in sorted(gs, key=lambda g: (rows[meta[g]['id']]['mix'], int(rows[meta[g]['id']]['idx']))):
            r = rows[meta[g]['id']]
            prev = [win_tuple(rows[meta[e]['id']], own[e]) for e in earlier.get(g, []) if e in own]
            Xg = np.array(Xh[off[g]:off[g + 1]]); Xg[:, -NH:] = hist_feats(prev)
            S = J.ens_scores(ms_h, Xg); j = int(np.argmax(S)); own[g] = meta[g]['T'][j]['win']
            picks['hist_self'][g] = own[g]; margin['hist_self'][g] = float(S[j] - S[0])
    def run(tr, te):
        mb = J.train_ensemble(tr, BD, k=K); mh = J.train_ensemble(tr, HD, k=K)
        for g in te:
            for a, ms, XX in (('base', mb, Xb), ('hist_tf', mh, Xh)):
                S = J.ens_scores(ms, np.array(XX[off[g]:off[g + 1]])); j = int(np.argmax(S))
                picks[a][g] = meta[g]['T'][j]['win']; margin[a][g] = float(S[j] - S[0])
        score_seq(mh, te)
        # POP mode: a constant 'neutral style dial' = the training groups' mean history (DJ-balanced like training), no feedback loop
        trd = [g for g in tr if sets[g] == 'dev' and HF[g][0] > 0]
        w = 1.0 / np.sqrt(np.array([collections.Counter(djs[x] for x in trd)[djs[g]] for g in trd], float))
        pop = np.average(HF[trd], axis=0, weights=w); pop[0] = 6
        for g in te:
            Xg = np.array(Xh[off[g]:off[g + 1]]); Xg[:, -NH:] = pop
            S = J.ens_scores(mh, Xg); j = int(np.argmax(S)); picks['hist_pop'][g] = meta[g]['T'][j]['win']; margin['hist_pop'][g] = float(S[j] - S[0])
    for f in range(5):
        tr = [g for g in dev if fold_of[djs[g]] != f] + prefs; te = [g for g in dev if fold_of[djs[g]] == f]
        run(tr, te); print('fold', f, len(te), round(time.time() - t0), 's', flush=True)
    oos = [g for g in range(len(meta)) if sets[g] in ('fresh', 'protrans') and meta[g]['id'] in rows]
    run(dev + prefs, oos); print('oos', len(oos), round(time.time() - t0), 's', flush=True)
    # baselines
    pack = R.load_pack(); allg = [g for g in dev + oos if meta[g]['id'] in rows]
    rg = R.predict_rows(pack, [rows[meta[g]['id']] for g in allg])
    defw = lambda r: ['n', int(r['dex'] + r['dX'] - 1), None, int(r['dcue'] - 1), int(r['dX'])]
    picks['engine_default'] = {g: defw(rows[meta[g]['id']]) for g in allg}
    picks['ridegate'] = {g: (d['win'] if not d.get('is_default') and d.get('win') else defw(rows[meta[g]['id']])) for g, d in zip(allg, rg)}
    # majority length baseline: ridegate exit/cue with the most common pro length in training (16 -> per set majority)
    res = dict(doc=__doc__, K=K, env={k: os.environ.get(k) for k in ('JOINT_LEN_BAL', 'JOINT_DJ_BAL', 'JOINT_LEAVES', 'JOINT_NEST', 'JOINT_LEN_W')}, sets={})
    per = {}
    for st, gs in (('dev_oof', dev), ('fresh100', [g for g in oos if sets[g] == 'fresh']), ('official33', [g for g in oos if sets[g] == 'protrans'])):
        gs = [g for g in gs if meta[g]['id'] in rows]; mixes = [rows[meta[g]['id']]['mix'] for g in gs]; o = dict(n=len(gs), n_mixes=len(set(mixes)))
        E = {}
        for a, pk in picks.items():
            ee = [err(rows[meta[g]['id']], pk[g]) for g in gs]; E[a] = ee
            ex = np.array([x[0] for x in ee]); cu = np.array([x[1] for x in ee])
            Ls = collections.Counter(B3(int(pk[g][4])) for g in gs)
            sty = collections.Counter(C.style(rows[meta[g]['id']]['sa'], rows[meta[g]['id']]['sb'], int(pk[g][1]) - int(pk[g][4]), int(pk[g][3]), int(pk[g][4])) for g in gs)
            o[a] = dict(place=round(float((ex + cu).mean()), 2), exit_err=round(float(ex.mean()), 2), cue_err=round(float(cu.mean()), 2),
                        **{f'exit_hit{t}': round(float((ex <= t).mean()), 3) for t in (4, 8, 16)}, **{f'cue_hit{t}': round(float((cu <= t).mean()), 3) for t in (4, 8, 16)},
                        len_hit=round(float(np.mean([x[2] for x in ee])), 3), len_mix={str(k): round(Ls[k] / len(gs), 3) for k in (8, 16, 32)},
                        style_mix={s: round(sty[s] / len(gs), 3) for s in ('drop>drop', 'drop>in', 'out>drop', 'out>in')})
            per.setdefault(st, {})[a] = {meta[g]['id']: [round(x[0] + x[1], 2), int(pk[g][4])] for g, x in zip(gs, ee)}
        pl = collections.Counter(B3(float(rows[meta[g]['id']].get('pro_ov') or 16)) for g in gs)
        psty = collections.Counter(C.style(*pro_tuple(rows[meta[g]['id']])[3:5], *pro_tuple(rows[meta[g]['id']])[:3]) for g in gs)
        o['pro'] = dict(len_mix={str(k): round(pl[k] / len(gs), 3) for k in (8, 16, 32)}, style_mix={s: round(psty[s] / len(gs), 3) for s in ('drop>drop', 'drop>in', 'out>drop', 'out>in')})
        P_ = lambda a: np.array([x[0] + x[1] for x in E[a]])
        o['ci'] = {f'{a}-{b}': boot(P_(a) - P_(b), mixes) for a, b in (('base', 'ridegate'), ('hist_pop', 'ridegate'), ('hist_pop', 'base'), ('hist_self', 'ridegate'), ('hist_tf', 'ridegate'), ('hist_self', 'base'), ('hist_tf', 'base'), ('ridegate', 'engine_default'), ('base', 'engine_default'))}
        o['ci_len_hit'] = {f'{a}-{b}': boot(np.array([x[2] for x in E[a]]) - np.array([x[2] for x in E[b]]), mixes) for a, b in (('hist_self', 'base'), ('hist_tf', 'base'), ('hist_pop', 'base'), ('base', 'ridegate'))}
        # abstention / coverage: apply the model only on its most confident pairs (margin over the engine default), else ridegate
        cov = {}
        for a in ('base', 'hist_self'):
            mg = np.array([margin[a][g] for g in gs])
            for q in (0.25, 0.5, 0.75, 1.0):
                thr = np.quantile(mg, 1 - q) if q < 1 else -np.inf
                use = mg >= thr; e = np.where(use, P_(a), P_('ridegate'))
                cov[f'{a}@{int(q*100)}'] = dict(coverage=round(float(use.mean()), 3), place=round(float(e.mean()), 2))
        o['coverage'] = cov
        res['sets'][st] = o
    if 'ridegate' in picks: res['note_ridegate_dev'] = 'ridegate pack was fitted on these dev rows: its dev number is IN-SAMPLE (optimistic). fresh100 / official33 are out-of-sample for every arm.'
    json.dump(res, open(os.path.join(OUT, 'joint_hist_cv.json'), 'w'), indent=1); json.dump(per, open(os.path.join(OUT, 'joint_hist_per_pair.json'), 'w'))
    print(json.dumps({st: {a: (o[a]['place'] if isinstance(o.get(a), dict) and 'place' in o[a] else None) for a in list(picks)} for st, o in res['sets'].items()}), flush=True)
    print('CI', json.dumps({st: o['ci'] for st, o in res['sets'].items()}), flush=True); print('DONE', round(time.time() - t0), 's')
if __name__ == '__main__':
    main()

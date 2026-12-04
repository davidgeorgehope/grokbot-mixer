"""n1204 iteration 2 (copy of joint_lenhead_cv.py): add an exit-DEPTH style head (exitstyle_head.py, hist+struct: P(exit before
last drop) from the earlier transitions in this mix + track A structure). Arms j_exit (joint argmax inside predicted early/late class),
j_both (inside predicted class AND style length bucket). Iteration 1 doc follows.
 a SEPARATE blend-length head conditions BOTH pickers (new: n1202 tried history columns inside the ranker and
soft-length relabel; n1203 a global per-length tilt). lenhead_probe.py showed pair/track structure barely predicts the pro's length
bucket, while the DJ's earlier blend lengths in the same mix (strict idx order) do (dev OOF hit 0.53 vs 0.32 majority).
Arms (joint = same v24lb recipe / folds / OOS sets / CI as n1202-n1203; head probabilities = lenhead_probe_P.json, OOF on dev):
  base            joint argmax
  j_struct        joint argmax inside the struct-only head's bucket (deployable on any pair)
  j_style         joint argmax inside the style head's bucket (style = pro's earlier transitions in this mix; teacher-forced)
  j_style_gate    j_style only when head conf >= th, else joint argmax; th picked on dev OOF from {0.4,0.5,0.6}, then frozen for OOS
  ridegate        live default window
  rg_style(_gate) ridegate exit END and cue kept, X set to the style head's bucket (same gate)
Locked holdout not touched."""
import json, os, sys, collections, time
import numpy as np
H = '/workspace/mixes/protrans/replica'; sys.path[:0] = [H, os.path.dirname(H), os.path.join(H, 'prefs_1127'), os.path.join(H, 'nightly_1202_work')]
for k, v in (('JOINT_LEN_BAL', '1'), ('JOINT_DJ_BAL', '1'), ('JOINT_LEAVES', '7'), ('JOINT_NEST', '150'), ('JOINT_LEN_W', '4')): os.environ.setdefault(k, v)
import joint_picker as J, ridegate_live as R
import joint_hist_cv as JH
import census as C
W = os.path.dirname(os.path.abspath(__file__)); SRC = os.path.join(H, 'joint_work'); K = int(os.environ.get('HK', 8)); LB = [8, 16, 32]
PH = json.load(open(os.path.join(W, 'lenhead_probe_P.json'))); PE = json.load(open(os.path.join(W, 'exitstyle_P.json')))['hist+struct']
def early(sa, x):
    dr = sa.get('drops') or []; return bool(len(dr) >= 2 and x < dr[-1][0])
NOMATCH = collections.Counter()
def main():
    t0 = time.time()
    meta = json.load(open(os.path.join(SRC, 'meta.json'))); z0 = np.load(os.path.join(SRC, 'feats.npz'))
    rows = {r['id']: r for r in R.load_all_built() if r['set'] in ('dev', 'fresh', 'protrans')}
    grp = z0['grp']; off = np.concatenate([[0], np.cumsum(grp)]); sets = z0['sets']; djs = z0['djs']
    dev = [g for g in range(len(meta)) if sets[g] == 'dev']; prefs = [g for g in range(len(meta)) if sets[g] == 'pref']
    udj = sorted({djs[g] for g in dev}); rng = np.random.RandomState(7); rng.shuffle(udj); fold_of = {d: i % 5 for i, d in enumerate(udj)}
    X = np.load(os.path.join(SRC, 'X32.npy'), mmap_mode='r')
    S = {}
    def run(tr, te, tag):
        ms = J.train_ensemble(tr, SRC, k=K)
        for g in te: S[g] = J.ens_scores(ms, np.array(X[off[g]:off[g + 1]]))
        print(tag, len(te), round(time.time() - t0), 's', flush=True)
    for f in range(5):
        run([g for g in dev if fold_of[djs[g]] != f] + prefs, [g for g in dev if fold_of[djs[g]] == f], f'fold{f}')
    oos = [g for g in range(len(meta)) if sets[g] in ('fresh', 'protrans') and meta[g]['id'] in rows]
    run(dev + prefs, oos, 'full')
    allg = [g for g in dev + oos if meta[g]['id'] in rows and meta[g]['id'] in PH['style_tf']]
    pack = R.load_pack(); rg = R.predict_rows(pack, [rows[meta[g]['id']] for g in allg])
    defw = lambda r: ['n', int(r['dex'] + r['dX'] - 1), None, int(r['dcue'] - 1), int(r['dX'])]
    RG = {g: (d['win'] if not d.get('is_default') and d.get('win') else defw(rows[meta[g]['id']])) for g, d in zip(allg, rg)}
    def jpick(g, xb=None, ec=None, tag=None):
        T = meta[g]['T']; o = np.argsort(-S[g], kind='stable'); sa = rows[meta[g]['id']]['sa']
        ok = lambda w: (xb is None or JH.B3(int(w[4])) == xb) and (ec is None or early(sa, int(w[1]) - int(w[4]) + 1) == ec)
        ins = [k for k in o if ok(T[k]['win'])]
        if ins: return T[ins[0]]['win']
        if tag: NOMATCH[tag] += 1
        return T[o[0]]['win']
    def head(g, k):
        p = np.array(PH[k][meta[g]['id']]); return LB[int(p.argmax())], float(p.max())
    def rg_len(g, xb):
        w = list(RG[g]); r = rows[meta[g]['id']]; e, c = int(w[1]), int(w[3])
        if e - xb + 1 >= 0 and c + xb <= r['sb']['n_bars']: w[4] = xb
        return w
    def arms(th):
        P = {'j_exit': {}, 'j_both': {}, 'base': {}, 'j_struct': {}, 'j_style': {}, 'j_style_gate': {}, 'ridegate': {}, 'rg_style': {}, 'rg_style_gate': {}}
        for g in allg:
            xs, _ = head(g, 'struct'); xt, ct = head(g, 'style_tf')
            ec = PE[meta[g]['id']] >= 0.5; P['j_exit'][g] = jpick(g, ec=ec, tag='j_exit'); P['j_both'][g] = jpick(g, xt, ec, tag='j_both')
            P['base'][g] = jpick(g); P['j_struct'][g] = jpick(g, xs); P['j_style'][g] = jpick(g, xt)
            P['j_style_gate'][g] = jpick(g, xt) if ct >= th else jpick(g)
            P['ridegate'][g] = RG[g]; P['rg_style'][g] = rg_len(g, xt); P['rg_style_gate'][g] = rg_len(g, xt) if ct >= th else RG[g]
        return P
    def place(P, gs, a): return np.array([sum(JH.err(rows[meta[g]['id']], P[a][g])[:2]) for g in gs])
    devg = [g for g in allg if sets[g] == 'dev']
    tune = {th: float(place(arms(th), devg, 'j_style_gate').mean()) for th in (0.4, 0.5, 0.6)}
    th = min(tune, key=tune.get); P = arms(th)
    res = dict(nomatch=None, doc=__doc__, K=K, gate_tune_dev_place=tune, th=th, sets={})
    for st, gs in (('dev_oof', devg), ('fresh100', [g for g in allg if sets[g] == 'fresh']), ('official33', [g for g in allg if sets[g] == 'protrans'])):
        mixes = [rows[meta[g]['id']]['mix'] for g in gs]; o = dict(n=len(gs)); E = {}
        cov = np.mean([head(g, 'style_tf')[1] >= th for g in gs]); o['gate_coverage'] = round(float(cov), 3)
        for a, pk in P.items():
            ee = [JH.err(rows[meta[g]['id']], pk[g]) for g in gs]; ex = np.array([x[0] for x in ee]); cu = np.array([x[1] for x in ee])
            ovs = np.array([abs(int(pk[g][4]) - float(rows[meta[g]['id']].get('pro_ov') or 16)) for g in gs]); Ls = collections.Counter(JH.B3(int(pk[g][4])) for g in gs)
            sty = collections.Counter()
            for g in gs:
                r = rows[meta[g]['id']]; w = pk[g]; Xw = int(w[4]); sty[C.style(r['sa'], r['sb'], int(w[1]) - Xw, int(w[3]), Xw)] += 1
            o[a] = dict(place=round(float((ex + cu).mean()), 2), exit_err=round(float(ex.mean()), 2), cue_err=round(float(cu.mean()), 2), len_err_bars=round(float(ovs.mean()), 2),
                        len_hit=round(float(np.mean([x[2] for x in ee])), 3), len_mix={str(k): round(Ls[k] / len(gs), 3) for k in LB},
                        exit_hit=[round(float(np.mean(ex <= t)), 3) for t in (4, 8, 16)], cue_hit=[round(float(np.mean(cu <= t)), 3) for t in (4, 8, 16)],
                        style_mix={k: round(v / len(gs), 3) for k, v in sorted(sty.items())})
            E[a] = (ex + cu, ovs, np.array([x[2] for x in ee], float))
            o[a]['early_exit_share'] = round(float(np.mean([early(rows[meta[g]['id']]['sa'], int(pk[g][1]) - int(pk[g][4]) + 1) for g in gs])), 3)
        o['pro_len_mix'] = {str(k): round(sum(JH.B3(float(rows[meta[g]['id']].get('pro_ov') or 16)) == k for g in gs) / len(gs), 3) for k in LB}
        ps = collections.Counter(C.style(rows[meta[g]['id']]['sa'], rows[meta[g]['id']]['sb'], int(round(rows[meta[g]['id']]['pro_out'])) - 1, int(round(rows[meta[g]['id']]['pro_in'])) - 1, int(round(float(rows[meta[g]['id']].get('pro_ov') or 16)))) for g in gs)
        o['pro_style_mix'] = {k: round(v / len(gs), 3) for k, v in sorted(ps.items())}
        ci = {}
        for a, b in (('j_exit', 'base'), ('j_both', 'base'), ('j_both', 'j_style'), ('j_exit', 'ridegate'), ('j_both', 'ridegate'), ('j_struct', 'base'), ('j_style', 'base'), ('j_style_gate', 'base'), ('base', 'ridegate'), ('j_style', 'ridegate'), ('j_style_gate', 'ridegate'), ('rg_style', 'ridegate'), ('rg_style_gate', 'ridegate')):
            for i, m in enumerate(('place', 'len_err', 'len_hit')): ci[f'{a}-{b}_{m}'] = JH.boot(E[a][i] - E[b][i], mixes)
        o['pro_early_exit_share'] = round(float(np.mean([early(rows[meta[g]['id']]['sa'], rows[meta[g]['id']]['pro_out']) for g in gs])), 3)
        o['ci'] = ci; res['sets'][st] = o
    json.dump(res, open(os.path.join(W, 'joint_style_cv.json'), 'w'), indent=1); print('NOMATCH', dict(NOMATCH))
    print(json.dumps({k: {a: (v[a] if a in ('n', 'gate_coverage') else {m: v[a][m] for m in ('place', 'len_err_bars', 'len_hit', 'len_mix')}) for a in v if a not in ('ci', 'pro_len_mix', 'pro_style_mix', 'pro_early_exit_share')} for k, v in res['sets'].items()}, indent=0))
    print('DONE', round(time.time() - t0))
if __name__ == '__main__':
    main()

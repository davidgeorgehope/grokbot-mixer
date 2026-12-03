"""n1203 iteration 1: learned per-length score offsets (label-shift / prior correction) for the joint picker, nested CV.
Diagnosis (n1202 + dev27 renders): joint over-picks 8-bar blends (dev27 59% vs pro 33%), rarely 16 (15% vs 56%); its overlap error is
worse than the default on every rendered cohort, and soft-length relabelling did not fix length error. Hypothesis: the ranker's length
preference is mis-calibrated vs the pro marginal, not missing information. Arm 'lp': S' = z(S) + b[len bucket], b (8/32 relative to 16)
fit by grid search on INNER grouped-by-DJ CV (3 inner folds, OOF scores) of each outer training fold, objective = mean (exit+cue place
error + |X - pro_overlap|) bars. No hand-coded style; offsets are learned from pro data only. Same v24lb recipe, folds, OOS sets and CI
protocol as n1202 joint_hist_cv / joint_softlen_cv. Locked holdout not touched (not in the export's dev/fresh/protrans sets)."""
import json, os, sys, collections, time, itertools
import numpy as np
H = '/workspace/mixes/protrans/replica'; sys.path[:0] = [H, os.path.dirname(H), os.path.join(H, 'prefs_1127'), os.path.join(H, 'nightly_1202_work')]
for k, v in (('JOINT_LEN_BAL', '1'), ('JOINT_DJ_BAL', '1'), ('JOINT_LEAVES', '7'), ('JOINT_NEST', '150'), ('JOINT_LEN_W', '4')): os.environ.setdefault(k, v)
import joint_picker as J, ridegate_live as R
import joint_hist_cv as JH
OUT = os.path.join(H, 'nightly_1203_work', 'jlenprior'); SRC = os.path.join(H, 'joint_work'); K = int(os.environ.get('HK', 8))
GRID = np.arange(-1.5, 1.51, 0.25)
def main():
    t0 = time.time(); os.makedirs(OUT, exist_ok=True)
    meta = json.load(open(os.path.join(SRC, 'meta.json'))); z0 = np.load(os.path.join(SRC, 'feats.npz'))
    rows = {r['id']: r for r in R.load_all_built() if r['set'] in ('dev', 'fresh', 'protrans')}
    grp = z0['grp']; off = np.concatenate([[0], np.cumsum(grp)]); sets = z0['sets']; djs = z0['djs']
    dev = [g for g in range(len(meta)) if sets[g] == 'dev']; prefs = [g for g in range(len(meta)) if sets[g] == 'pref']
    udj = sorted({djs[g] for g in dev}); rng = np.random.RandomState(7); rng.shuffle(udj); fold_of = {d: i % 5 for i, d in enumerate(udj)}
    X = np.load(os.path.join(SRC, 'X32.npy'), mmap_mode='r')
    # per-candidate decision errors (only for groups with a pro row)
    CE = {}
    for g in range(len(meta)):
        r = rows.get(meta[g]['id'])
        if r is None: continue
        ov = float(r.get('pro_ov') or 16); a = []
        for t in meta[g]['T']:
            e, c, _ = JH.err(r, t['win']); a.append((e + c, abs(int(t['win'][4]) - ov), JH.B3(int(t['win'][4]))))
        CE[g] = np.array(a, float)
    print('cand errors', len(CE), round(time.time() - t0), 's', flush=True)
    def zs(S): S = np.asarray(S, float); return (S - S.mean()) / (S.std() + 1e-9)
    def scores(ms, gs): return {g: zs(J.ens_scores(ms, np.array(X[off[g]:off[g + 1]]))) for g in gs}
    def pick(S, g, b): return int(np.argmax(S + np.where(CE[g][:, 2] == 8, b[0], np.where(CE[g][:, 2] == 32, b[1], 0.0))))
    def fit_b(SC):
        best = None
        for b in itertools.product(GRID, GRID):
            o = np.mean([CE[g][pick(S, g, b), 0] + CE[g][pick(S, g, b), 1] for g, S in SC.items()])
            if best is None or o < best[0] - 1e-9 or (abs(o - best[0]) < 1e-9 and abs(b[0]) + abs(b[1]) < abs(best[1][0]) + abs(best[1][1])): best = (o, b)
        return best
    picks = {'base': {}, 'lp': {}}; fitted = []
    def run(tr, te, tag):
        trd = [g for g in tr if g in CE and sets[g] == 'dev']; ud = sorted({djs[g] for g in trd}); r2 = np.random.RandomState(11); r2.shuffle(ud)
        inner = {d: i % 3 for i, d in enumerate(ud)}; SC = {}
        for f in range(3):
            ms = J.train_ensemble([g for g in tr if not (g in CE and sets[g] == 'dev' and inner.get(djs[g]) == f)], SRC, k=K)
            SC.update(scores(ms, [g for g in trd if inner[djs[g]] == f]))
        obj, b = fit_b(SC); base_obj = fit_b.__defaults__ if False else np.mean([CE[g][int(np.argmax(S)), 0] + CE[g][int(np.argmax(S)), 1] for g, S in SC.items()])
        fitted.append(dict(tag=tag, b8=float(b[0]), b32=float(b[1]), inner_obj=round(float(obj), 2), inner_base=round(float(base_obj), 2), n_inner=len(SC)))
        ms = J.train_ensemble(tr, SRC, k=K); ST = scores(ms, te)
        for g in te:
            picks['base'][g] = meta[g]['T'][int(np.argmax(ST[g]))]['win']
            picks['lp'][g] = meta[g]['T'][pick(ST[g], g, b) if g in CE else int(np.argmax(ST[g]))]['win']
        print(tag, fitted[-1], round(time.time() - t0), 's', flush=True)
    for f in range(5):
        run([g for g in dev if fold_of[djs[g]] != f] + prefs, [g for g in dev if fold_of[djs[g]] == f], f'fold{f}')
    oos = [g for g in range(len(meta)) if sets[g] in ('fresh', 'protrans') and meta[g]['id'] in rows]
    run(dev + prefs, oos, 'full')
    pack = R.load_pack(); allg = [g for g in dev + oos if meta[g]['id'] in rows]
    rg = R.predict_rows(pack, [rows[meta[g]['id']] for g in allg])
    defw = lambda r: ['n', int(r['dex'] + r['dX'] - 1), None, int(r['dcue'] - 1), int(r['dX'])]
    picks['ridegate'] = {g: (d['win'] if not d.get('is_default') and d.get('win') else defw(rows[meta[g]['id']])) for g, d in zip(allg, rg)}
    res = dict(doc=__doc__, K=K, fitted_offsets=fitted, sets={})
    for st, gs in (('dev_oof', dev), ('fresh100', [g for g in oos if sets[g] == 'fresh']), ('official33', [g for g in oos if sets[g] == 'protrans'])):
        gs = [g for g in gs if meta[g]['id'] in rows]; mixes = [rows[meta[g]['id']]['mix'] for g in gs]; o = dict(n=len(gs)); E = {}
        for a, pk in picks.items():
            ee = [JH.err(rows[meta[g]['id']], pk[g]) for g in gs]; E[a] = ee; ex = np.array([x[0] for x in ee]); cu = np.array([x[1] for x in ee])
            ovs = np.array([abs(int(pk[g][4]) - float(rows[meta[g]['id']].get('pro_ov') or 16)) for g in gs]); Ls = collections.Counter(JH.B3(int(pk[g][4])) for g in gs)
            o[a] = dict(place=round(float((ex + cu).mean()), 2), exit_err=round(float(ex.mean()), 2), cue_err=round(float(cu.mean()), 2), len_err_bars=round(float(ovs.mean()), 2),
                        len_hit=round(float(np.mean([x[2] for x in ee])), 3), len_mix={str(k): round(Ls[k] / len(gs), 3) for k in (8, 16, 32)},
                        exit_hit8=round(float(np.mean(ex <= 8)), 3), cue_hit8=round(float(np.mean(cu <= 8)), 3))
            E[a + '_ov'] = ovs
        Pl = lambda a: np.array([x[0] + x[1] for x in E[a]])
        o['pro_len_mix'] = {str(k): round(sum(JH.B3(float(rows[meta[g]['id']].get('pro_ov') or 16)) == k for g in gs) / len(gs), 3) for k in (8, 16, 32)}
        o['ci'] = {'lp-base': JH.boot(Pl('lp') - Pl('base'), mixes), 'lp-ridegate': JH.boot(Pl('lp') - Pl('ridegate'), mixes), 'base-ridegate': JH.boot(Pl('base') - Pl('ridegate'), mixes),
                   'lp-base_len_err': JH.boot(E['lp_ov'] - E['base_ov'], mixes), 'lp-ridegate_len_err': JH.boot(E['lp_ov'] - E['ridegate_ov'], mixes),
                   'lp-base_len_hit': JH.boot(np.array([x[2] for x in E['lp']]) - np.array([x[2] for x in E['base']]), mixes)}
        res['sets'][st] = o
    json.dump(res, open(os.path.join(OUT, 'joint_lenprior_cv.json'), 'w'), indent=1)
    print(json.dumps(res['sets'], indent=0)[:5000]); print('DONE', round(time.time() - t0))
if __name__ == '__main__':
    main()

"""n1202 iteration 2 (after joint_hist_cv): graded blend-length relevance for the joint picker.
Diagnosis: joint's worst pairs are 8-bar mid-track exits; overlap error is worse than the default on every rendered cohort; 16 bars is
almost never chosen (pro ~32-40%). The label gives length credit only when X falls in the pro's hard bucket (<=11 -> 8, <=23 -> 16, else 32),
so a 12-bar pro overlap teaches '8 right, 16 wrong'. Arm 'soft': length credit = max(0, 1 - |log2(X / pro_overlap)|) (continuous, no
hand style), then the same LEN_BAL class scaling and integer rounding as v24lb. Everything else identical to arm 'base' (v24lb recipe).
Same folds / OOS / CI protocol as joint_hist_cv.py."""
import json, os, sys, collections, shutil, time
import numpy as np
H = '/workspace/mixes/protrans/replica'; sys.path[:0] = [H, os.path.dirname(H), os.path.join(H, 'prefs_1127'), os.path.join(H, 'nightly_1202_work')]
for k, v in (('JOINT_LEN_BAL', '1'), ('JOINT_DJ_BAL', '1'), ('JOINT_LEAVES', '7'), ('JOINT_NEST', '150'), ('JOINT_LEN_W', '4')): os.environ.setdefault(k, v)
import joint_picker as J, ridegate_live as R, census as C
import joint_hist_cv as JH
OUT = os.path.join(H, 'nightly_1202_work', 'jsoft'); SRC = os.path.join(H, 'joint_work'); K = int(os.environ.get('HK', 8))
_orig_load = J._load
def _soft_load(src=J.WORK):
    z, off = _orig_load(src)
    if 'src_soft' not in src: return z, off
    meta = json.load(open(os.path.join(src, 'meta.json'))); grp = z['grp']; yp = z['yparts']
    ov = np.array([float(m['pro'][2] or 16) for m in meta]); cls = np.array([0 if o <= 11 else 1 if o <= 23 else 2 for o in ov])
    gw0 = z['gw'].copy()   # already DJ-balanced by _orig_load when JOINT_DJ_BAL=1
    share = np.array([gw0[cls == c].sum() for c in range(3)]); share = share / share.sum()
    Xs = np.concatenate([[t['win'][4] for t in m['T']] for m in meta]).astype(float)
    ovr = np.repeat(ov, grp); clsr = np.repeat(cls, grp)
    soft = np.clip(1 - np.abs(np.log2(Xs / np.maximum(ovr, 1))), 0, 1)
    z['y'] = yp[:, 0] + yp[:, 1] + np.rint(J.LEN_W / (3 * share[clsr]) * soft)
    return z, off
J._load = _soft_load
def main():
    t0 = time.time(); os.makedirs(OUT, exist_ok=True)
    SD = os.path.join(OUT, 'src_soft')
    if not os.path.exists(os.path.join(SD, 'X32.npy')):
        os.makedirs(SD, exist_ok=True); z0 = np.load(os.path.join(SRC, 'feats.npz'))
        np.savez(os.path.join(SD, 'feats.npz'), **{k: z0[k] for k in z0.files if k != 'X'}); shutil.copy(os.path.join(SRC, 'meta.json'), SD)
        os.symlink(os.path.join(SRC, 'X32.npy'), os.path.join(SD, 'X32.npy'))
    BD = os.path.join(H, 'nightly_1202_work', 'jhist', 'src_base')
    meta = json.load(open(os.path.join(SRC, 'meta.json'))); z0 = np.load(os.path.join(SRC, 'feats.npz'))
    rows = {r['id']: r for r in R.load_all_built() if r['set'] in ('dev', 'fresh', 'protrans')}
    grp = z0['grp']; off = np.concatenate([[0], np.cumsum(grp)]); sets = z0['sets']; djs = z0['djs']
    dev = [g for g in range(len(meta)) if sets[g] == 'dev']; prefs = [g for g in range(len(meta)) if sets[g] == 'pref']
    udj = sorted({djs[g] for g in dev}); rng = np.random.RandomState(7); rng.shuffle(udj); fold_of = {d: i % 5 for i, d in enumerate(udj)}
    X = np.load(os.path.join(SRC, 'X32.npy'), mmap_mode='r'); picks = {'base': {}, 'soft': {}}
    def run(tr, te):
        for a, src in (('base', BD), ('soft', SD)):
            ms = J.train_ensemble(tr, src, k=K)
            for g in te:
                S = J.ens_scores(ms, np.array(X[off[g]:off[g + 1]])); picks[a][g] = meta[g]['T'][int(np.argmax(S))]['win']
    for f in range(5):
        run([g for g in dev if fold_of[djs[g]] != f] + prefs, [g for g in dev if fold_of[djs[g]] == f]); print('fold', f, round(time.time() - t0), 's', flush=True)
    oos = [g for g in range(len(meta)) if sets[g] in ('fresh', 'protrans') and meta[g]['id'] in rows]
    run(dev + prefs, oos)
    pack = R.load_pack(); allg = [g for g in dev + oos if meta[g]['id'] in rows]
    rg = R.predict_rows(pack, [rows[meta[g]['id']] for g in allg])
    defw = lambda r: ['n', int(r['dex'] + r['dX'] - 1), None, int(r['dcue'] - 1), int(r['dX'])]
    picks['ridegate'] = {g: (d['win'] if not d.get('is_default') and d.get('win') else defw(rows[meta[g]['id']])) for g, d in zip(allg, rg)}
    res = dict(doc=__doc__, K=K, sets={})
    for st, gs in (('dev_oof', dev), ('fresh100', [g for g in oos if sets[g] == 'fresh']), ('official33', [g for g in oos if sets[g] == 'protrans'])):
        gs = [g for g in gs if meta[g]['id'] in rows]; mixes = [rows[meta[g]['id']]['mix'] for g in gs]; o = dict(n=len(gs)); E = {}
        for a, pk in picks.items():
            ee = [JH.err(rows[meta[g]['id']], pk[g]) for g in gs]; E[a] = ee; ex = np.array([x[0] for x in ee]); cu = np.array([x[1] for x in ee])
            ovs = np.array([abs(int(pk[g][4]) - float(rows[meta[g]['id']].get('pro_ov') or 16)) for g in gs])
            Ls = collections.Counter(JH.B3(int(pk[g][4])) for g in gs)
            o[a] = dict(place=round(float((ex + cu).mean()), 2), exit_err=round(float(ex.mean()), 2), cue_err=round(float(cu.mean()), 2), len_err_bars=round(float(ovs.mean()), 2),
                        len_hit=round(float(np.mean([x[2] for x in ee])), 3), len_mix={str(k): round(Ls[k] / len(gs), 3) for k in (8, 16, 32)})
            E[a + '_ov'] = ovs
        Pl = lambda a: np.array([x[0] + x[1] for x in E[a]])
        o['ci'] = {'soft-base': JH.boot(Pl('soft') - Pl('base'), mixes), 'soft-ridegate': JH.boot(Pl('soft') - Pl('ridegate'), mixes),
                   'soft-base_len_err': JH.boot(E['soft_ov'] - E['base_ov'], mixes), 'soft-base_len_hit': JH.boot(np.array([x[2] for x in E['soft']]) - np.array([x[2] for x in E['base']]), mixes)}
        res['sets'][st] = o
    json.dump(res, open(os.path.join(OUT, 'joint_softlen_cv.json'), 'w'), indent=1)
    print(json.dumps(res['sets'], indent=0)[:4000]); print('DONE', round(time.time() - t0))
if __name__ == '__main__':
    main()

"""Grader score (locked grader, read-only, heldout split) as a function of training budget.
mode base: snapshot 7f7db302c5 (LambdaMART k=32). One training to NMAX trees per seed; LightGBM prefixes are exact, so score@n uses num_iteration=n.
mode tt:   snapshot 49fe992a0b (LGB k=24 cached + two-tower NN retrained per nn_epochs, plus nn_w=0 control)."""
from common import *
import lightgbm as lgb
mode = sys.argv[1]; seeds = [int(s) for s in sys.argv[2].split(',')]; THREADS = 2
NMAX_ARG = int(sys.argv[3]) if len(sys.argv) > 3 else 400; K_ARG = int(sys.argv[4]) if len(sys.argv) > 4 else None; TAG = sys.argv[5] if len(sys.argv) > 5 else ''
D = grader.load('heldout'); out = {'mode': mode, 'rows': []}
cache = {}; CUR = {'n': None}
def cached_lgb(nmax):
    def f(X, y, grp, sw, cfg, seed, threads):
        key = (seed, X.shape[0])
        if key not in cache:
            t0 = time.process_time(); wl = time.time(); ms = []
            for i in range(cfg['k']):
                m = lgb.LGBMRanker(objective='lambdarank', n_estimators=nmax, num_leaves=cfg['leaves'], learning_rate=cfg['lr'], min_child_samples=cfg['mcs'], reg_lambda=cfg['l2'], subsample=cfg['subsample'],
                                   subsample_freq=1, colsample_bytree=cfg['colsample'], random_state=seed * 1000 + i, verbose=-1, n_jobs=threads, label_gain=list(range(32)))
                m.fit(X, y, group=grp, sample_weight=sw); ms.append(m.booster_)
            cache[key] = (ms, time.process_time() - t0, time.time() - wl); print('trained lgb', seed, 'cpu', round(cache[key][1]), 'wall', round(cache[key][2]), flush=True)
        ms = cache[key][0]; n = CUR['n']
        return lambda Xg: np.mean([b.predict(Xg, num_iteration=n, num_threads=threads) for b in ms], 0)
    return f
def score(cand, seed):
    t = time.time(); r = grader.evaluate(cand, seed, 'heldout', THREADS, D=D)
    return dict(sim=r['sim'], sim_param=r['sim_param'], place=r['place'], far=r['far'], curve=r['curve'], ovl_band=r['ovl_band'], ovl_mel=r['ovl_mel'], len_tvd=r['len_tvd'], eval_wall=time.time() - t)
if mode == 'base':
    cand = load_cand('/workspace/mixes/hillclimb_research/base/candidate.py'); NMAX = NMAX_ARG
    if K_ARG: cand.CONFIG['place']['k'] = K_ARG
    cand.rank.lambdamart = cached_lgb(NMAX)
    for seed in seeds:
        for n in [g for g in [5, 10, 20, 40, 75, 150, 250, 400, 600, 800, 1000, 1200] if g <= NMAX]:
            CUR['n'] = n; r = score(cand, seed); r.update(seed=seed, n=n); out['rows'].append(r); print('base', seed, n, round(r['sim'], 3), 'place', round(r['place'], 3), flush=True)
            json.dump(out, open(f'out/p3_base{TAG}.json', 'w'))
        if cache: k = next(iter(cache)); out.setdefault('train_cpu', {})[seed] = cache[k][1]
else:
    cand = load_cand('/workspace/mixes/hillclimb_research/tt/candidate.py')
    cand.rank.lambdamart = cached_lgb(cand.CONFIG['place']['nest']); CUR['n'] = cand.CONFIG['place']['nest']
    for seed in seeds:
        for E, nn_w in [(0, 0.0), (20, 0.25), (40, 0.25), (80, 0.25), (160, 0.25), (320, 0.25)]:
            cand.CONFIG['place']['nn_w'] = nn_w; cand.CONFIG['place']['nn_epochs'] = max(E, 1)
            t0 = time.process_time(); wl = time.time(); r = score(cand, seed); r.update(seed=seed, nn_epochs=E, nn_w=nn_w, cpu_total=time.process_time() - t0, wall_total=time.time() - wl)
            out['rows'].append(r); print('tt', seed, E, nn_w, round(r['sim'], 3), 'place', round(r['place'], 3), 'wall', round(r['wall_total']), flush=True)
            json.dump(out, open('out/p3_tt.json', 'w'))

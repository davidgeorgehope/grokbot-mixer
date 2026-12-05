"""Placement trainers. The grader never imports this; candidate.fit_placement does."""
import numpy as np


def lambdamart(X, y, grp, sw, cfg, seed, threads):
    import lightgbm as lgb
    models = []
    for i in range(cfg['k']):
        m = lgb.LGBMRanker(objective='lambdarank', n_estimators=cfg['nest'], num_leaves=cfg['leaves'],
                           learning_rate=cfg['lr'], min_child_samples=cfg['mcs'], reg_lambda=cfg['l2'],
                           subsample=cfg['subsample'], subsample_freq=1, colsample_bytree=cfg['colsample'],
                           random_state=seed * 1000 + i, verbose=-1, n_jobs=threads, label_gain=list(range(32)))
        m.fit(X, y, group=grp, sample_weight=sw); models.append(m.booster_)
    return lambda Xg: np.mean([b.predict(Xg, num_threads=threads) for b in models], 0)

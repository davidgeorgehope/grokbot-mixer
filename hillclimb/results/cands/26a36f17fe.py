"""EDITABLE (the only file in the fence). Learns from pro blends only: the grader hands in TRAIN arrays.
fit_placement -> scores (exit, cue, length) triples per pair; fit_curves -> 32 per-deck fader + low/mid/high EQ curve
params per pair. Baseline = the live joint picker (LambdaMART ensemble) + the BAND_EQ v4-style template scorer."""
import numpy as np

# CONFIG-BEGIN
CONFIG = {'place': {'k': 12, 'leaves': 15, 'mcs': 40, 'nest': 250, 'lr': 0.05, 'subsample': 0.7, 'colsample': 0.7,
                    'l2': 0.0, 'len_w': 2.0, 'dj_pow': 0.0},
          'curve': {'k_min': 4, 'k_max': 10, 'nest': 80, 'mcs': 60, 'leaves': 15, 'lr': 0.05, 'temp': 1.0}}
# CONFIG-END


def fit_placement(X, y3, grp, gw, djs, cfg, seed, threads):
    import lightgbm as lgb
    c = cfg['place']
    y = np.rint(y3[:, 0] + y3[:, 1] + c['len_w'] * y3[:, 2]).clip(0, 31)
    n = {}
    for d in djs: n[d] = n.get(d, 0) + 1
    w = gw * np.array([n[d] ** -c['dj_pow'] for d in djs]); w = w / w.mean()
    keep = w > 0; idx = np.repeat(keep, grp)
    sw = np.repeat(w[keep], grp[keep])
    models = []
    for i in range(c['k']):
        m = lgb.LGBMRanker(objective='lambdarank', n_estimators=c['nest'], num_leaves=c['leaves'], learning_rate=c['lr'],
                           min_child_samples=c['mcs'], reg_lambda=c['l2'], subsample=c['subsample'], subsample_freq=1,
                           colsample_bytree=c['colsample'], random_state=seed * 1000 + i, verbose=-1, n_jobs=threads,
                           label_gain=list(range(32)))
        m.fit(X[idx], y[idx], group=grp[keep], sample_weight=sw)
        models.append(m.booster_)
    return lambda Xg: np.mean([b.predict(Xg, num_threads=threads) for b in models], axis=0)


def fit_curves(X, V, djs, cfg, seed, threads):
    import lightgbm as lgb
    from sklearn.cluster import KMeans
    from sklearn.metrics import silhouette_score
    c = cfg['curve']
    med = np.nanmedian(V, 0); Vi = np.where(np.isnan(V), med, V)
    mu, sd = Vi.mean(0), Vi.std(0) + 1e-6; Z = (Vi - mu) / sd
    sil = {k: silhouette_score(Z, KMeans(k, n_init=10, random_state=seed).fit(Z).labels_) for k in range(c['k_min'], c['k_max'] + 1)}
    K = max(sil, key=sil.get); lab = KMeans(K, n_init=20, random_state=seed).fit(Z).labels_
    cent = np.array([np.median(Vi[lab == k], 0) for k in range(K)]); prior = np.bincount(lab, minlength=K) / len(lab)
    clf = lgb.LGBMClassifier(objective='multiclass', n_estimators=c['nest'], min_child_samples=c['mcs'], num_leaves=c['leaves'],
                             learning_rate=c['lr'], subsample=0.8, subsample_freq=1, colsample_bytree=0.8, verbose=-1,
                             n_jobs=threads, random_state=seed).fit(X, lab)
    def pred(Xe):
        p = clf.predict_proba(Xe)
        s = c['temp'] * np.log(p + 1e-9) + (1 - c['temp']) * np.log(prior[clf.classes_] + 1e-9)
        return cent[clf.classes_[np.argmax(s, 1)]]
    return pred

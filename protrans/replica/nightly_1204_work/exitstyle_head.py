"""n1204 iteration 2 head: P(pro exits EARLY = exit start before track A's last drop) from (a) the DJ's earlier transitions in the
same mix (strict idx order, teacher-forced: share early so far, last early, n) and (b) + track structure. Logistic, nested C,
5-fold grouped-by-DJ OOF on dev, trained-on-all-dev for fresh100/official33. Writes exitstyle_P.json {variant: {id: p_early}}."""
import json, os, sys, collections
import numpy as np
H = '/workspace/mixes/protrans/replica'; sys.path[:0] = [H, os.path.dirname(H)]
import ridegate_live as R
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
def early(sa, x):
    dr = sa.get('drops') or []; return bool(len(dr) >= 2 and x < dr[-1][0])
def struct(s):
    n = s['n_bars']; dr = s.get('drops') or []
    return [n, len(dr), (dr[-1][0] if dr else n) / max(n, 1), n - (dr[-1][0] if dr else n)]
rows = [r for r in R.load_all_built() if r['set'] in ('dev', 'fresh', 'protrans')]
bm = collections.defaultdict(list)
for r in rows: bm[r['mix']].append(r)
IDS, FH, FS, Y, SET, DJ, MIX = [], [], [], [], [], [], []
for m, rs in bm.items():
    rs.sort(key=lambda r: r['idx'])
    for r in rs:
        prev = [early(p['sa'], p['pro_out']) for p in rs if p['idx'] < r['idx']]
        FH.append([len(prev), np.mean(prev) if prev else np.nan, float(prev[-1]) if prev else np.nan]); FS.append(struct(r['sa']))
        Y.append(int(early(r['sa'], r['pro_out']))); IDS.append(r['id']); SET.append(r['set']); DJ.append(r['dj']); MIX.append(m)
FH, FS, Y, SET, DJ = np.array(FH, float), np.array(FS, float), np.array(Y), np.array(SET), np.array(DJ)
def model(C): return make_pipeline(SimpleImputer(strategy='median'), StandardScaler(), LogisticRegression(C=C, max_iter=2000))
def fitpred(Xtr, ytr, Xte, g):
    ug = sorted(set(g)); r2 = np.random.RandomState(11); r2.shuffle(ug); inner = np.array([{d: i % 3 for i, d in enumerate(ug)}[x] for x in g]); best = None
    for C in (0.01, 0.03, 0.1, 0.3, 1.0):
        ll = [np.mean(-np.log(np.clip(model(C).fit(Xtr[inner != f], ytr[inner != f]).predict_proba(Xtr[inner == f])[np.arange((inner == f).sum()), ytr[inner == f]], 1e-6, 1))) for f in range(3)]
        if best is None or np.mean(ll) < best[0]: best = (np.mean(ll), C)
    return model(best[1]).fit(Xtr, ytr).predict_proba(Xte)[:, 1]
dev = np.where(SET == 'dev')[0]; udj = sorted(set(DJ[dev])); rng = np.random.RandomState(7); rng.shuffle(udj); fold = {d: i % 5 for i, d in enumerate(udj)}
out = {}; rep = {}
for name, X in (('hist', FH), ('hist+struct', np.hstack([FH, FS])), ('struct', FS)):
    P = np.zeros(len(Y))
    for f in range(5):
        tr = np.array([i for i in dev if fold[DJ[i]] != f]); te = np.array([i for i in dev if fold[DJ[i]] == f]); P[te] = fitpred(X[tr], Y[tr], X[te], DJ[tr])
    oos = np.where(SET != 'dev')[0]; P[oos] = fitpred(X[dev], Y[dev], X[oos], DJ[dev])
    out[name] = {i: round(float(p), 4) for i, p in zip(IDS, P)}
    for st in ('dev', 'fresh', 'protrans'):
        ix = SET == st; maj = max(Y[ix].mean(), 1 - Y[ix].mean()) if False else None
        trmaj = int(Y[dev].mean() >= 0.5)
        rep.setdefault(st, dict(n=int(ix.sum()), pro_early=round(float(Y[ix].mean()), 3), majority_acc=round(float(np.mean(Y[ix] == trmaj)), 3)))[name] = dict(acc=round(float(np.mean((P[ix] >= 0.5) == Y[ix])), 3), pred_early=round(float(np.mean(P[ix] >= 0.5)), 3))
json.dump(out, open('exitstyle_P.json', 'w')); json.dump(rep, open('exitstyle_head.json', 'w'), indent=1); print(json.dumps(rep, indent=1))

"""n1204 probe: is the pro's blend-length bucket (8/16/32) predictable from (a) track structure only (deployable for any pair),
(b) + DJ-style from the pro's EARLIER transitions in the same mix (strict idx order, teacher-forced; = style-conditioned picker),
vs majority (16 = ridegate's constant). 5-fold grouped-by-DJ CV on dev; train-all-dev -> fresh100 / official33. No locked holdout rows
(load_all_built sets dev/fresh/protrans only)."""
import json, os, sys, collections
import numpy as np
H = '/workspace/mixes/protrans/replica'; sys.path[:0] = [H, os.path.dirname(H)]
import ridegate_live as R
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
B3 = lambda x: 8 if x <= 11 else 16 if x <= 23 else 32
LB = [8, 16, 32]
def struct(s):
    n = s['n_bars']; dr = s.get('drops') or []; ie = s.get('intro_end') or (dr[0][0] if dr else 0)
    os_ = s.get('outro_start') or n; me = s.get('music_end') or n; lastd = dr[-1][1] if dr else n
    bd = (dr[1][0] - dr[0][1]) if len(dr) > 1 else 0
    return [n, ie, n - os_, me - lastd, len(dr), bd, ie / max(n, 1), (n - lastd) / max(n, 1)]
def feats(r, prev):
    f = struct(r['sa']) + struct(r['sb']) + [(r['bpm'] or [None, None])[0] or np.nan, ((r['bpm'][0] - r['bpm'][1]) if r['bpm'] and None not in r['bpm'] else np.nan), min(r['idx'], 30)]
    if prev:
        L = [B3(p) for p in prev]; n = len(L)
        h = [n, L.count(8) / n, L.count(16) / n, L.count(32) / n, float(np.mean(np.log2(np.maximum(prev, 2)))), np.log2(max(prev[-1], 2))]
    else: h = [0] + [np.nan] * 5
    return f, h
rows = [r for r in R.load_all_built() if r['set'] in ('dev', 'fresh', 'protrans')]
bymix = collections.defaultdict(list)
for r in rows: bymix[r['mix']].append(r)
bydj = collections.defaultdict(list)
for r in rows: bydj[r['dj']].append(r)
def refstyle(r):
    o = [float(p.get('pro_ov') or 16) for p in bydj[r['dj']] if p['mix'] != r['mix']]
    if not o: return [0] + [np.nan] * 4
    L = [B3(x) for x in o]; n = len(L)
    return [min(n, 50), L.count(8) / n, L.count(16) / n, L.count(32) / n, float(np.mean(np.log2(np.maximum(o, 2))))]
FR = []
FS, FH, Y, OV, SET, DJ, MIX, IDS = [], [], [], [], [], [], [], []
for m, rs in bymix.items():
    rs.sort(key=lambda r: r['idx'])
    for r in rs:
        prev = [float(p.get('pro_ov') or 16) for p in rs if p['idx'] < r['idx']]
        f, h = feats(r, prev); FS.append(f); FH.append(h); ov = float(r.get('pro_ov') or 16)
        Y.append(LB.index(B3(ov))); OV.append(ov); SET.append(r['set']); DJ.append(r['dj']); MIX.append(m); IDS.append(r['id']); FR.append(refstyle(r))
FS, FH, Y, OV = np.array(FS, float), np.array(FH, float), np.array(Y), np.array(OV); FR = np.array(FR, float); SET = np.array(SET); DJ = np.array(DJ); MIX = np.array(MIX)
def model(C): return make_pipeline(SimpleImputer(strategy='median'), StandardScaler(), LogisticRegression(C=C, max_iter=2000))
def boot(d, g, n=4000):
    d = np.asarray(d, float); ug = sorted(set(g)); rng = np.random.RandomState(20261204); idx = {u: np.where(g == u)[0] for u in ug}
    bs = [d[np.concatenate([idx[u] for u in rng.choice(ug, len(ug))])].mean() for _ in range(n)]
    return [round(float(d.mean()), 3), round(float(np.percentile(bs, 2.5)), 3), round(float(np.percentile(bs, 97.5)), 3)]
dev = np.where(SET == 'dev')[0]; udj = sorted(set(DJ[dev])); rng = np.random.RandomState(7); rng.shuffle(udj); fold = {d: i % 5 for i, d in enumerate(udj)}
CS = [0.01, 0.03, 0.1, 0.3, 1.0]
def fitpred(Xtr, ytr, Xte, groups_tr):
    # nested: choose C by inner 3-fold grouped CV log-loss
    ug = sorted(set(groups_tr)); r2 = np.random.RandomState(11); r2.shuffle(ug); inner = np.array([{d: i % 3 for i, d in enumerate(ug)}[g] for g in groups_tr]); best = None
    for C in CS:
        ll = []
        for f in range(3):
            tr, te = inner != f, inner == f
            p = model(C).fit(Xtr[tr], ytr[tr]).predict_proba(Xtr[te]); ll.append(-np.mean(np.log(np.clip(p[np.arange(te.sum()), ytr[te]], 1e-6, 1))))
        if best is None or np.mean(ll) < best[0]: best = (np.mean(ll), C)
    return model(best[1]).fit(Xtr, ytr).predict_proba(Xte), best[1]
out = {}
for name, X in (('struct', FS), ('struct+style_tf', np.hstack([FS, FH])), ('style_tf', FH), ('style_ref', FR), ('struct+style_ref', np.hstack([FS, FR]))):
    P = np.zeros((len(Y), 3)); Cs = []
    for f in range(5):
        tr = np.array([i for i in dev if fold[DJ[i]] != f]); te = np.array([i for i in dev if fold[DJ[i]] == f])
        P[te], C = fitpred(X[tr], Y[tr], X[te], DJ[tr]); Cs.append(C)
    oos = np.where(SET != 'dev')[0]; P[oos], C = fitpred(X[dev], Y[dev], X[oos], DJ[dev]); Cs.append(C)
    out[name] = dict(P=P, Cs=Cs)
res = {}
for st, idx in (('dev_oof', dev), ('fresh100', np.where(SET == 'fresh')[0]), ('official33', np.where(SET == 'protrans')[0])):
    o = dict(n=len(idx), pro_mix={str(b): round(float(np.mean(Y[idx] == i)), 3) for i, b in enumerate(LB)})
    hit16 = (Y[idx] == 1).astype(float); err16 = np.abs(16 - OV[idx])
    o['majority16'] = dict(hit=round(hit16.mean(), 3), len_err=round(err16.mean(), 2))
    for name, d in out.items():
        p = d['P'][idx]; pred = p.argmax(1); hit = (pred == Y[idx]).astype(float); err = np.abs(np.array(LB)[pred] - OV[idx])
        conf = p.max(1)
        o[name] = dict(hit=round(hit.mean(), 3), len_err=round(err.mean(), 2), logloss=round(float(-np.mean(np.log(np.clip(p[np.arange(len(idx)), Y[idx]], 1e-6, 1)))), 3),
                       pred_mix={str(b): round(float(np.mean(pred == i)), 3) for i, b in enumerate(LB)}, Cs=d['Cs'],
                       ci_hit_vs16=boot(hit - hit16, MIX[idx]), ci_err_vs16=boot(err - err16, MIX[idx]))
        for th in (0.5, 0.6, 0.7):  # abstention: use head only when confident, else 16
            pa = np.where(conf >= th, pred, 1); h2 = (pa == Y[idx]).astype(float); e2 = np.abs(np.array(LB)[pa] - OV[idx])
            o[name][f'gate{th}'] = dict(coverage=round(float(np.mean(conf >= th)), 3), hit=round(h2.mean(), 3), len_err=round(e2.mean(), 2), ci_err_vs16=boot(e2 - err16, MIX[idx]))
    res[st] = o
json.dump({k: {i: [round(float(x), 4) for x in p] for i, p in zip(IDS, v['P'])} for k, v in out.items()}, open('lenhead_probe_P.json', 'w'))
json.dump(dict(doc=__doc__, ids=None, sets=res), open('lenhead_probe.json', 'w'), indent=1)
print(json.dumps(res, indent=1))

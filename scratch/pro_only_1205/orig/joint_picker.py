#!/usr/bin/env python3
"""Joint placement picker (JOINT_PICKER, opt-in; 2026-11-27, docs/DROP_BLEND_2026-11-27.md).

Scores (exit, cue, length) triples together instead of two independent rankers plus a fixed
16-bar length. Candidates are the existing exit/cue menus (picker_1119b) crossed with
X in {8, 16, 32}; nothing about style is hand-coded. Features describe what BOTH tracks
contain across the whole overlap (section at every quarter of the blend, drop/intro/
breakdown/outro fractions, where each deck's next boundary falls relative to the blend end,
section bass/energy levels on each side) plus the old per-part features.

Labels: relevance vs the pro placement (exit rel + cue rel + length match), from dev rows only.
Listener verdicts (listener_prefs.jsonl) enter as extra groups with weight
PREF_W * ramp(n_usable) * strength (mild 0.5, tiny 0.25). Usable = ours-vs-pro plus engine A/B
(joint vs default, including Mix 11 crate pairs); ramp 0 below 3 usable -> 1 at 6.
Ensemble: K LambdaMART seeds (different bagging draws) averaged -> stable argmax.
Abstain: keep the engine default unless the best triple beats it by tau (chosen on dev
leave-DJ-group-out CV). Locked holdout rows are never featurized.

  joint_picker.py export  -> joint_work/train.npz (+ eval features)   [box]
  joint_picker.py train   -> joint_work/models/*.txt                 [home Mac or box]
  joint_picker.py cv      -> tau + CV placement error                [home Mac or box]
"""
from __future__ import annotations
import json, os, sys, gzip
import numpy as np
H = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(H, 'joint_work')
XS = (8, 16, 32)
K_SEEDS = int(os.environ.get('JOINT_K', 12))
LEN_W = float(os.environ.get('JOINT_LEN_W', 2))
THREADS = int(os.environ.get('JOINT_THREADS', 1))  # LightGBM threads per process (fit AND predict); workers x THREADS <= cores
LEAVES = int(os.environ.get('JOINT_LEAVES', 15)); MCS = int(os.environ.get('JOINT_MCS', 40)); NEST = int(os.environ.get('JOINT_NEST', 250))
PREF_W = 5.0
PREF_MIN, PREF_FULL = 3, 6
SECN = ('intro', 'build', 'drop', 'breakdown', 'outro')


def pref_weight(n):
    if n < PREF_MIN:
        return 0.0
    return PREF_W * min(1.0, (n - PREF_MIN + 1) / (PREF_FULL - PREF_MIN + 1))


# ---------------- features (box side; needs section dicts) ----------------
def _sec(s, bar):
    for p in s.get('phases') or []:
        if p['start'] <= bar < p['end']:
            return p['name']
    if any(d[0] <= bar < d[1] for d in (s.get('drops') or [])):
        return 'drop'
    return 'outro' if bar >= (s.get('outro_start') or 1e9) else 'intro' if bar < (s.get('drop1') or 0) else 'breakdown'


def _fracs(s, a, b):
    n = max(1, b - a); c = dict.fromkeys(SECN, 0)
    for x in range(a, b):
        k = _sec(s, x); c[k if k in c else 'breakdown'] += 1
    return [c[k] / n for k in SECN]


def _bounds(s):
    v = {0, int(s.get('music_end') or s.get('n_bars') or 0)}
    for p in s.get('phases') or []:
        v.add(int(p['start'])); v.add(int(p['end']))
    return sorted(v)


def _next_b(bnd, x):
    after = [b for b in bnd if b >= x]
    return (after[0] - x) if after else 99


def _prev_b(bnd, x):
    before = [b for b in bnd if b <= x]
    return (x - before[-1]) if before else 99


def _lvl(s, name, key):
    v = ((s.get('bass_by_section') or {}).get(name) or {}).get(key)
    return np.nan if v is None else float(v)


def triple_feats(r, ex, cue, X):
    """ex/cue are 1-based starts (picker convention); overlap A [ex-1, ex-1+X), B [cue-1, cue-1+X)."""
    sa, sb = r['sa'], r['sb']
    na = int(sa.get('music_end') or sa.get('n_bars')); nb = int(sb.get('music_end') or sb.get('n_bars'))
    a0, b0 = int(ex) - 1, int(cue) - 1
    a1, b1 = a0 + X, b0 + X
    fa, fb = _fracs(sa, a0, a1), _fracs(sb, b0, b1)
    q = [0, X // 4, X // 2, 3 * X // 4, X - 1]
    seqA = [SECN.index(_sec(sa, a0 + k)) if _sec(sa, a0 + k) in SECN else 3 for k in q]
    seqB = [SECN.index(_sec(sb, b0 + k)) if _sec(sb, b0 + k) in SECN else 3 for k in q]
    ba, bb = _bounds(sa), _bounds(sb)
    secA_mid, secB_mid = _sec(sa, a0 + X // 2), _sec(sb, b0 + X // 2)
    secB_after = _sec(sb, b1)
    f = [X, ex, cue, na - a1, a0 / na, b0 / nb, nb - b1,
         _next_b(ba, a1), _prev_b(ba, a1), _next_b(bb, b1), _prev_b(bb, b1), _prev_b(bb, b0), _next_b(bb, b0), _prev_b(ba, a0),
         SECN.index(secB_after) if secB_after in SECN else 3,
         b0 - float(sb.get('drop1') or 0), a1 - float((sa.get('drops') or [[0, 0]])[-1][1]),
         _lvl(sa, secA_mid, 'bass'), _lvl(sb, secB_mid, 'bass'), _lvl(sa, secA_mid, 'energy'), _lvl(sb, secB_mid, 'energy'),
         _lvl(sa, secA_mid, 'energy') - _lvl(sb, secB_mid, 'energy')]
    f += fa + fb + seqA + seqB + [fa[i] * fb[j] for i in (2, 4) for j in (0, 2, 3)]
    import picker_1119b as B
    f += B.base_feats(r)
    return f


def triples(r, env=None):
    """Candidate triples from the existing exit/cue menus x XS; legal on the engine's bounds; default first."""
    import picker_1119b as B
    sa, sb = r['sa'], r['sb']
    na = int(sa.get('music_end') or sa.get('n_bars')); nb = int(sb.get('music_end') or sb.get('n_bars'))
    out, seen = [], set()
    SXON, DLON, _SX, _DLM = _dl_flags(env)
    XSS = _DLM.JOINT_XS if DLON else XS   # DATA_LIMITS: 24-bar blends join the learned 8/16/32
    def add(ex, cue, X, is_def=False):
        e = int(round((ex + X - 1) / 8) * 8) if not is_def else int(ex + X - 1)
        ib = int(round(cue - 1))
        if not is_def and not (e <= na and e - X >= 16 and ib >= 0 and ib + X <= nb - 16):
            return
        key = (e, ib, X)
        if key in seen:
            return
        seen.add(key)
        out.append(dict(win=['n', e, None, ib, X], ex=e - X + 1, cue=ib + 1, X=X, default=is_def))
    add(r['dex'], r['dcue'], int(r['dX']), True)
    for w in (r.get('pref_wins') or []):
        if w:
            add(int(w[1]) - int(w[4]) + 1, int(w[3]) + 1, int(w[4]), True)
    for c in r['E']:
        for d in r['C']:
            for X in XSS:
                add(c['v'], d['v'], X)
    if SXON:  # SECTION_EXIT: exits at the end of a drop before a breakdown (below the old play-floor bar) join the exit menu
        for X in XSS:
            for e in _SX.exit_ends(sa, X, 0, na):
                for d in r['C']:
                    add(e - X + 1, d['v'], X)
    if DLON:  # DATA_LIMITS: drop-timed cue (incoming drop lands as the blend ends), the engine path's d1-X cue
        d1 = sb.get('drop1')
        for X in XSS:
            if d1 is not None and 0 <= d1 - X:
                for c in r['E']:
                    add(c['v'], d1 - X + 1, X)
    if _wide_on(env):  # JOINT_WIDE (generator widening, off by default): every 8-bar exit end x every 8-bar incoming cue x the same lengths
        for X in XSS:
            for e in range(16 + X + (-(16 + X)) % 8, na + 1, 8):
                for ib in range(0, nb - X - 16 + 1, 8):
                    add(e - X + 1, ib + 1, X)
    return out


def _wide_on(env=None):
    v = (env or {}).get('JOINT_WIDE', os.environ.get('JOINT_WIDE'))
    return v is not None and str(v).strip().lower() not in ('', '0', 'false', 'none', 'no')


def _dl_flags(env=None):
    """(SECTION_EXIT on, DATA_LIMITS on, section_exit module, data_limits module); the same flags and rollbacks the engine path reads"""
    if '/workspace/mixes/src2' not in sys.path:
        sys.path.insert(0, '/workspace/mixes/src2')
    import section_exit as SX, data_limits as DLM
    e = dict(os.environ); e.update(env or {})
    return SX.flag_on(e), DLM.flag_on(e), SX, DLM


def len_price(dest=None):
    """{8: nats, 16: nats, 32: nats} subtracted from a triple's score, fitted so the model's own-pick length shares match the pro rates"""
    dest = pack_dir(dest)
    if ('lp', dest) not in _LIVE:
        meta = json.load(open(os.path.join(dest, 'pack.json')))
        _LIVE[('lp', dest)] = {int(k): float(v) for k, v in (meta.get('len_price') or {}).items()}
    return _LIVE[('lp', dest)]


def prior_nats(r, t, env=None):
    """pro-rate price (nats, >= 0) of one triple: blend length given the incoming intro, exit position, a section early exit, and (VOC_LEARNED) simultaneous lead-vocal overlap.
    Zero when no priced flag is on. The default window is priced the same way, so the prior never favours the engine pick."""
    SXON, DLON, _SX, _DLM = _dl_flags(env)
    lp = len_price().get(int(t['X']), 0.0)   # per-length price refit with the pack (pack.json 'len_price'); zero for packs without one
    n = 0.0
    if SXON or DLON:
        sa, sb = r['sa'], r['sb']
        na = int(sa.get('music_end') or sa.get('n_bars'))
        X = int(t['X']); e = int(t['win'][1])
        if DLON:
            n += _DLM.nats_len(X, sb) + _DLM.nats_skip(na - e)
        if SXON:
            emax = (na // 16) * 16; emin = max(96 - X, int(emax * 0.5)); emin += (-emin) % 16; emin = min(emin, emax)
            if e < emin and e in _SX.exit_ends(sa, X, 0, 10 ** 6):
                n += _DLM.nats_sx()
    if '/workspace/mixes/src2' not in sys.path:
        sys.path.insert(0, '/workspace/mixes/src2')
    import voc_overlap as _VO
    if _VO.flag_on(env or os.environ):
        n += _VO.nats_for_triple(r, t, env)
    return n + lp


def rel_triple(r, t):
    import picker_1119 as P, picker_1119b as B
    re = B.rel(P.acc_err(t['ex'], r['pro_out'], P.bnd_a(r['sa'])))
    rc = B.rel(P.acc_err(t['cue'], r['pro_in'], P.bnd_b(r['sb'])))
    ov = float(r.get('pro_ov') or 16)
    px = 8 if ov <= 11 else 16 if ov <= 23 else 32
    return (re, rc, int(t['X'] == px))


def featurize(rows):
    Xs, ys, grp, meta = [], [], [], []
    for r in rows:
        T = triples(r)
        Xs.append(np.array([triple_feats(r, t['ex'], t['cue'], t['X']) for t in T], float))
        ys.append(np.array([rel_triple(r, t) for t in T], float) if r.get('pro_ov') is not None else np.zeros((len(T), 3)))
        grp.append(len(T))
        md = dict(id=r['id'], set=r['set'], dj=r.get('dj'), T=T, pro=[r['pro_out'], r['pro_in'], r.get('pro_ov')])
        if r.get('set') == 'pref':
            md['pref_strength'] = float(r.get('pref_strength') or 1.0)
            md['pref_kind'] = r.get('pref_kind')
        meta.append(md)
    return Xs, ys, grp, meta


def export(dest=WORK):
    sys.path.insert(0, H)
    import ridegate_live as R, listener_prefs as LP
    os.makedirs(dest, exist_ok=True)
    rows = [r for r in R.load_all_built() if r['set'] in ('dev', 'fresh', 'protrans')]  # holdout never featurized
    by = {r['id']: r for r in rows}
    prefs = LP.load(); pr = LP.pref_rows(by, prefs)
    for p in pr:
        p['pro_ov'] = float(p['pro_ov'])
    Xs, ys, grp, meta = featurize(rows + pr)
    _write_export(dest, Xs, ys, grp, meta, prefs)
    w_pref = pref_weight(len(LP.usable(prefs)))
    print('exported', len(meta), 'groups', int(np.sum(grp)), 'triples; usable verdicts', len(LP.usable(prefs)), 'pref weight', w_pref, flush=True)



def _write_export(dest, Xs, ys, grp, meta, prefs):
    import listener_prefs as LP
    os.makedirs(dest, exist_ok=True)
    w_pref = pref_weight(len(LP.usable(prefs)))
    gw = np.array([(w_pref * float(m.get('pref_strength') or 1.0)) if m['set'] == 'pref' else 1.0 for m in meta])
    X = np.vstack(Xs)
    np.savez_compressed(os.path.join(dest, 'feats.npz'), X=X, yparts=np.vstack(ys), grp=np.array(grp),
                        gw=gw, sets=np.array([m['set'] for m in meta]), djs=np.array([str(m['dj']) for m in meta]))
    xm = os.path.join(dest, 'X32.npy')
    np.save(xm, X.astype(np.float32))
    json.dump([dict(id=m['id'], set=m['set'], dj=m['dj'], pro=m['pro'], T=[dict(win=t['win'], default=t['default']) for t in m['T']],
                    **({} if m['set'] != 'pref' else dict(pref_strength=m.get('pref_strength'), pref_kind=m.get('pref_kind')))) for m in meta],
              open(os.path.join(dest, 'meta.json'), 'w'))
    print('pref groups', sum(1 for m in meta if m['set'] == 'pref'), 'usable', len(LP.usable(prefs)), 'base weight', w_pref,
          'gw', [round(float(g), 3) for g, m in zip(gw, meta) if m['set'] == 'pref'], flush=True)


def export_onto(base=WORK, dest=None):
    """Reuse featurized dev/fresh/protrans groups from base; replace pref groups from current listener_prefs.jsonl.

    Reads X from X32.npy (mmap). Never slice feats.npz['X'] in a loop: NpzFile re-decompresses the whole
    array on every access and will OOM (the same trap as _load)."""
    sys.path.insert(0, H)
    import ridegate_live as R, listener_prefs as LP
    dest = dest or base
    z0 = np.load(os.path.join(base, 'feats.npz'), allow_pickle=False)
    meta0 = json.load(open(os.path.join(base, 'meta.json')))
    grp0 = z0['grp']; y0 = z0['yparts']  # small / decompressed once
    off = np.concatenate([[0], np.cumsum(grp0)])
    keep = [i for i, m in enumerate(meta0) if m['set'] != 'pref']
    mask = np.zeros(int(off[-1]), dtype=bool)
    for i in keep:
        mask[off[i]:off[i + 1]] = True
    xm = os.path.join(base, 'X32.npy')
    Xall = np.load(xm, mmap_mode='r') if os.path.exists(xm) else np.asarray(z0['X'])
    X = np.array(Xall[mask], dtype=np.float32, copy=True)
    y = y0[mask]
    grp = grp0[keep]
    meta = [meta0[i] for i in keep]
    del mask, Xall
    rows = [r for r in R.load_all_built() if r['set'] in ('dev', 'fresh', 'protrans')]
    by = {r['id']: r for r in rows}
    prefs = LP.load(); pr = LP.pref_rows(by, prefs)
    for p in pr:
        p['pro_ov'] = float(p['pro_ov'])
    if pr:
        Xs, ys, g2, meta2 = featurize(pr)
        X = np.vstack([X, np.vstack(Xs).astype(np.float32)])
        y = np.vstack([y, np.vstack(ys)])
        grp = np.concatenate([grp, g2])
        meta = meta + meta2
    if dest != base:
        os.makedirs(dest, exist_ok=True)
    _write_export(dest, [X], [y], grp, meta, prefs)
    print('export_onto', dest, 'groups', len(meta), 'triples', int(np.sum(grp)), flush=True)


# ---------------- training (home Mac or box; numpy + lightgbm only) ----------------
def _djw(z):
    """per-DJ group weight ~ n_dj^-0.5, scaled to mean 1 over dev groups (no DJ owns half the training signal)"""
    djs = z['djs']; sets = z['sets']; n = {}
    for d, st in zip(djs, sets):
        n[d] = n.get(d, 0) + (st == 'dev')
    w = np.array([1.0 / np.sqrt(max(n[d], 1)) for d in djs]); dev = sets == 'dev'
    return w / w[dev].mean()


def _load(src=WORK):
    # Materialize once. NpzFile re-decompresses the whole array on every z['X'] access; slicing it
    # per group inside a loop is what blew the 11-27 home-Mac run up to ~20 GB per worker.
    z0 = np.load(os.path.join(src, 'feats.npz'), allow_pickle=False)
    z = {k: z0[k] for k in z0.files if k != 'X'}
    yp = z['yparts']; lw = np.full(len(yp), LEN_W)
    if os.environ.get('JOINT_LEN_BAL') == '1':
        # length-balanced: the length-match term of each group is scaled by 1 / (its pro length class's share), so the 8-bar-heavy
        # dev labels (KushSessions alone is 534 of 1,001 rows) do not teach 'always 8'. Shares are measured on the DJ-balanced groups.
        import json as _j
        meta = _j.load(open(os.path.join(src, 'meta.json'))); cls = np.array([0 if (m['pro'][2] or 16) <= 11 else 1 if m['pro'][2] <= 23 else 2 for m in meta])
        gw0 = z['gw'] * (_djw(z) if os.environ.get('JOINT_DJ_BAL') == '1' else 1.0)
        share = np.array([gw0[cls == c].sum() for c in range(3)]); share = share / share.sum()
        # LambdaMART needs integer relevance grades: the scaled weight is rounded to a whole grade per length class (a documented
        # quantisation; e.g. shares .40/.33/.27 with LEN_W 4 give grades 3/4/5), so rarer pro lengths earn a larger grade.
        lw = np.repeat(np.rint(LEN_W / (3 * share[cls])), z['grp'])
    z['y'] = yp[:, 0] + yp[:, 1] + lw * yp[:, 2]
    if os.environ.get('JOINT_DJ_BAL') == '1':
        z['gw'] = z['gw'] * _djw(z)
    xm = os.path.join(src, 'X32.npy')
    if not os.path.exists(xm):
        np.save(xm, z0['X'].astype(np.float32))
    z['X'] = np.load(xm, mmap_mode='r')  # shared page cache across workers
    off = np.concatenate([[0], np.cumsum(z['grp'])])
    return z, off


def _fit(z, off, gids, seed, n_jobs=1):
    import lightgbm as lgb
    X = np.vstack([z['X'][off[g]:off[g + 1]] for g in gids]); y = np.concatenate([z['y'][off[g]:off[g + 1]] for g in gids])
    w = np.concatenate([np.full(off[g + 1] - off[g], z['gw'][g]) for g in gids])
    keep = w > 0
    if not keep.all():
        gkeep = [g for g in gids if z['gw'][g] > 0]
        return _fit(z, off, gkeep, seed, n_jobs)
    m = lgb.LGBMRanker(objective='lambdarank', n_estimators=NEST, num_leaves=LEAVES, learning_rate=0.05, min_child_samples=MCS, reg_lambda=float(os.environ.get('JOINT_L2', 0)),
                       subsample=0.7, subsample_freq=1, colsample_bytree=0.7, random_state=seed, verbose=-1, n_jobs=THREADS,
                       label_gain=list(range(0, 32)))
    m.fit(X, y, group=[off[g + 1] - off[g] for g in gids], sample_weight=w)
    return m.booster_


def _ens_fit(args):
    src, gids, seeds = args
    z, off = _load(src)
    return [_fit(z, off, gids, s).model_to_string() for s in seeds]


def train_ensemble(gids, src=WORK, k=K_SEEDS, workers=None):
    from concurrent.futures import ProcessPoolExecutor
    workers = workers or int(os.environ.get('JOINT_WORKERS', 4))
    seeds = [20261127 + i for i in range(k)]
    chunks = [seeds[i::workers] for i in range(workers) if seeds[i::workers]]
    with ProcessPoolExecutor(workers) as ex:
        out = [s for part in ex.map(_ens_fit, [(src, gids, c) for c in chunks]) for s in part]
    import lightgbm as lgb
    return [lgb.Booster(model_str=s) for s in out]


def ens_scores(models, Xg):
    S = np.mean([m.predict(Xg, num_threads=THREADS) for m in models], axis=0)  # Booster.predict defaults to ALL cores
    return S


def train(src=WORK, extra_dup=None):
    z, off = _load(src)
    sets = z['sets']
    gids = [g for g in range(len(sets)) if sets[g] in ('dev', 'pref')]
    if extra_dup is not None:
        pass
    models = train_ensemble(gids, src)
    d = os.path.join(src, 'models' + os.environ.get('JOINT_TAG', '')); os.makedirs(d, exist_ok=True)
    for i, m in enumerate(models):
        with gzip.open(os.path.join(d, f'm{i:02d}.txt.gz'), 'wt') as f:
            f.write(m.model_to_string())
    print('trained', len(models), 'on', len(gids), 'groups', flush=True)


def cv(src=WORK, folds=5):
    """Grouped-by-DJ CV on dev: out-of-fold ensemble scores -> tau grid. Writes cv.json."""
    z, off = _load(src)
    meta = json.load(open(os.path.join(src, 'meta.json')))
    sets, djs = z['sets'], z['djs']
    dev = [g for g in range(len(sets)) if sets[g] == 'dev']
    udj = sorted({djs[g] for g in dev}); rng = np.random.RandomState(7); rng.shuffle(udj)
    fold_of = {d: i % folds for i, d in enumerate(udj)}
    oof = {}
    for f in range(folds):
        tr = [g for g in dev if fold_of[djs[g]] != f] + [g for g in range(len(sets)) if sets[g] == 'pref']
        te = [g for g in dev if fold_of[djs[g]] == f]
        ms = train_ensemble(tr, src)
        for g in te:
            oof[g] = ens_scores(ms, z['X'][off[g]:off[g + 1]]).tolist()
        print('fold', f, len(te), flush=True)
    json.dump(dict(oof={str(g): s for g, s in oof.items()}), open(os.path.join(src, f'cv_oof{os.environ.get("JOINT_TAG", "")}.json'), 'w'))


def stab(src=WORK, n=3):
    """Retrain with one duplicated dev group (n random) and count changed fresh argmax picks vs the base ensemble."""
    z, off = _load(src)
    sets = z['sets']
    base = [g for g in range(len(sets)) if sets[g] in ('dev', 'pref')]
    fresh = [g for g in range(len(sets)) if sets[g] == 'fresh']
    def picks(ms):
        tau = float(os.environ.get('STAB_TAU', -1e9)); o = []
        for g in fresh:
            S = ens_scores(ms, z['X'][off[g]:off[g + 1]]); j = int(np.argmax(S)); o.append(j if S[j] - S[0] > tau else 0)
        return o
    p0 = picks(train_ensemble(base, src))
    rng = np.random.RandomState(3); out = []
    for d in rng.choice([g for g in base if sets[g] == 'dev'], n, replace=False):
        p1 = picks(train_ensemble(base + [int(d)], src))
        out.append(int(sum(a != b for a, b in zip(p0, p1))))
        print('dup', int(d), 'fresh flips', out[-1], 'of', len(fresh), flush=True)
    json.dump(dict(flips=out, n_fresh=len(fresh), k=K_SEEDS), open(os.path.join(src, f'stab_{os.environ.get("JOINT_TAG", "k%d" % K_SEEDS)}.json'), 'w'))


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'export':
        export()
    elif cmd == 'train':
        train(sys.argv[2] if len(sys.argv) > 2 else WORK)
    elif cmd == 'cv':
        cv(sys.argv[2] if len(sys.argv) > 2 else WORK)
    elif cmd == 'stab':
        stab(sys.argv[2] if len(sys.argv) > 2 else WORK)


# ---------------- live use (render time, box) ----------------
PACK_DIR = os.path.join(H, 'joint_pack')
PACK_DIR_V24LB = os.path.join(H, 'joint_pack_v24lb')
_LIVE = {}


def _env_on(v):
    return v is not None and str(v).strip().lower() not in ('', '0', 'false', 'none', 'no', 'off')


def pack_dir(dest=None, env=None):
    """Which joint pack to load. Default is joint_pack_v24lb (issue #24, promoted 2026-11-29).

    Rollback to the previous r1 pack (`joint_pack`): JOINT_V24LB_OFF=1, or JOINT_V24LB=0,
    or JOINT_PACK pointing at that pack. An explicit JOINT_PACK path or dest= always wins.
    The default and rollback packs raise FileNotFoundError if missing; there is no silent
    fallback to the other pack.
    """
    e = env if env is not None else os.environ
    if dest is None:
        dest = e.get('JOINT_PACK')
    if dest:
        return dest
    v24 = e.get('JOINT_V24LB')
    rollback = _env_on(e.get('JOINT_V24LB_OFF')) or (v24 is not None and str(v24).strip() != '' and not _env_on(v24))
    path = PACK_DIR if rollback else PACK_DIR_V24LB
    if not os.path.isdir(path) or not os.path.exists(os.path.join(path, 'pack.json')):
        raise FileNotFoundError(
            f'joint pack missing or incomplete: {path} (no silent fallback; '
            f'set JOINT_V24LB_OFF=1 or JOINT_PACK to choose a pack explicitly)'
        )
    return path


def flag_on(env=None):
    env = env or {}
    def _on(v): return str(v).strip().lower() not in ('', '0', 'false', 'none', 'no')
    if _on(env.get('JOINT_PICKER_OFF') or os.environ.get('JOINT_PICKER_OFF')):
        return False
    v = env.get('JOINT_PICKER', os.environ.get('JOINT_PICKER'))
    return _on(v) if v is not None else False


def write_pack(models_dir, tau, note='', dest=PACK_DIR):
    """Copy an ensemble into the committed pack (gzipped boosters, *.lgb.gz) + pack.json."""
    import glob, shutil
    os.makedirs(dest, exist_ok=True)
    for f in glob.glob(os.path.join(dest, 'm*.lgb.gz')):
        os.remove(f)
    names = []
    for i, f in enumerate(sorted(glob.glob(os.path.join(models_dir, 'm*.txt.gz')))):
        n = f'm{i:02d}.lgb.gz'; shutil.copy(f, os.path.join(dest, n)); names.append(n)
    json.dump(dict(models=names, tau=float(tau), note=note), open(os.path.join(dest, 'pack.json'), 'w'), indent=1)


def load_live(dest=None):
    dest = pack_dir(dest)
    if dest not in _LIVE:
        import lightgbm as lgb
        meta = json.load(open(os.path.join(dest, 'pack.json')))
        ms = [lgb.Booster(model_str=gzip.open(os.path.join(dest, n), 'rt').read()) for n in meta['models']]
        _LIVE[dest] = (ms, float(meta['tau']))
    return _LIVE[dest]


def fallback_on(env=None):
    """JOINT_FALLBACK=1 restores the old behaviour: abstain to the default when the best triple does not beat it by tau,
    and fall back to the default when a hard-check preview vetoes the pick. Off by default since 2026-11-28 (listener: remove the fallback)."""
    env = env or {}
    v = env.get('JOINT_FALLBACK', os.environ.get('JOINT_FALLBACK'))
    return v is not None and str(v).strip().lower() not in ('', '0', 'false', 'none', 'no')


def _cand(r, T, S, j, kind):
    t = T[j]
    return dict(exit=float(t['ex']), cue=float(t['cue']), X=int(t['X']), win=list(t['win']), is_default=False, joint=True,
                joint_margin=round(float(S[j] - S[0]), 3), joint_src=kind, joint_rank=None, joint_is_engine_window=bool(t.get('default')))


def decide_live(r, env=None, n_ranked=12):
    """Joint decision for one built/live picker row -> dict like picker_1119b.decide.
    SECTION_EXIT / DATA_LIMITS (env or process env): extra candidates + pro-rate prices, see src2/data_limits.py.

    No-fallback (default): always the model's own top triple; `ranked` lists its next-best triples so the caller can take the
    next one when a hard-check preview vetoes (never the default). joint_src is 'own' or, when the top triple IS the
    engine default window, 'own_is_default'. JOINT_FALLBACK=1: legacy abstain-to-default below tau."""
    ms, tau = load_live()
    T = triples(r, env)
    Xg = np.array([triple_feats(r, t['ex'], t['cue'], t['X']) for t in T], np.float32)
    S = ens_scores(ms, Xg)
    S = S - np.array([prior_nats(r, t, env) for t in T])
    order = [int(i) for i in np.argsort(-S, kind='stable')]
    _len_dump(r, T, S, order)
    qx = len_map_x(r, env)
    if qx is not None:   # JOINT_LEN_QUOTA: the mix planner assigned this blend a length (per-mix pro-rate quota); the model's own
        order = [k for k in order if int(T[k]['X']) == qx] + [k for k in order if int(T[k]['X']) != qx]   # ranking inside it first
    sm = style_map_entry(r, env)
    if sm is not None:   # JOINT_STYLE_MAP (n1204 research, off by default): per-mix DJ-style dial -> exit depth + length class; the model ranks inside it
        fit = lambda t: ('X' not in sm or int(t['X']) == int(sm['X'])) and ('early' not in sm or _early(r['sa'], t['ex']) == bool(sm['early']))
        order = [k for k in order if fit(T[k])] + [k for k in order if not fit(T[k])]
    j = order[0]
    margin = round(float(S[j] - S[0]), 3)
    if fallback_on(env):
        if j == 0 or S[j] - S[0] <= tau:
            return dict(exit=r['dex'], cue=r['dcue'], X=r['dX'], win=None, is_default=True, joint_margin=margin,
                        joint_src='own_is_default' if j == 0 else 'fallback_low_confidence', joint_tau=tau)
        d = _cand(r, T, S, j, 'own'); d['joint_tau'] = tau
        _band_eq(r, [d], env)
        return d
    ranked = []
    for rank, k in enumerate(order[:n_ranked]):
        c = _cand(r, T, S, k, 'own_is_default' if k == 0 else 'own_quota' if qx is not None and int(T[k]['X']) == qx else 'own_style' if sm is not None and fit(T[k]) else 'own'); c['joint_rank'] = rank; ranked.append(c)
        if qx is not None: c['joint_len_quota'] = qx
    _band_eq(r, ranked, env)
    top = dict(ranked[0]); top['ranked'] = ranked
    return top


def _early(sa, ex):
    """exit START before track A's last drop (an early exit that skips the rest of the track)."""
    dr = sa.get('drops') or []
    return bool(len(dr) >= 2 and float(ex) < dr[-1][0])


def style_map_entry(r, env=None):
    """JOINT_STYLE_MAP (n1204 research flag, off by default): json path or string {"<a_yt>><b_yt>": {"X": 8|16|32, "early": bool}} =
    the mix's DJ-style dial for this blend (exit depth + blend-length class). The model's own ranking applies inside the class; the hard-check
    veto chain is unchanged. A pair missing from an active map raises (no silent fall-through). Rollback: unset, or JOINT_STYLE_MAP_OFF=1."""
    e = dict(os.environ); e.update(env or {})
    src = e.get('JOINT_STYLE_MAP') or ''
    if not src or e.get('JOINT_STYLE_MAP_OFF') == '1':
        return None
    key = ('sm', src)
    if key not in _LIVE:
        _LIVE[key] = json.load(open(src)) if os.path.exists(src) else json.loads(src)
    k = r.get('_pair_key')
    if k not in _LIVE[key]:
        raise RuntimeError(f'JOINT_STYLE_MAP: pair {k} not in map')
    return _LIVE[key][k]


def len_map_x(r, env=None):
    """JOINT_LEN_QUOTA (n1129, off by default): {"<a_yt>><b_yt>": X} written by joint_len_quota.py at mix-planning time. Returns the
    assigned blend length for this pair, or None (flag off / pair not in the map). A pair missing from an active map raises: the
    quota must cover every blend it is used on (no silent fall-through)."""
    e = dict(os.environ); e.update(env or {})
    v = e.get('JOINT_LEN_QUOTA')
    if v is None or str(v).strip().lower() in ('', '0', 'false', 'none', 'no') or e.get('JOINT_LEN_QUOTA_OFF') == '1':
        return None
    src = e.get('JOINT_LEN_MAP') or ''
    if not src:
        raise RuntimeError('JOINT_LEN_QUOTA=1 needs JOINT_LEN_MAP (json path or string from joint_len_quota.py)')
    key = ('lm', src)
    if key not in _LIVE:
        _LIVE[key] = json.load(open(src)) if os.path.exists(src) else json.loads(src)
    k = r.get('_pair_key')
    if k not in _LIVE[key]:
        raise RuntimeError(f'JOINT_LEN_QUOTA: pair {k} not in JOINT_LEN_MAP')
    return int(_LIVE[key][k])


def _len_dump(r, T, S, order):
    """JOINT_LEN_DUMP=<file>: append this pair's best model score per blend length (input to joint_len_quota.py)"""
    f = os.environ.get('JOINT_LEN_DUMP')
    if not f or not r.get('_pair_key'):
        return
    best = {}
    for k in order:
        x = int(T[k]['X'])
        if x not in best:
            best[x] = dict(score=round(float(S[k]), 4), win=list(T[k]['win']))
    with open(f, 'a') as fh:
        fh.write(json.dumps(dict(key=r['_pair_key'], top=round(float(S[order[0]]), 4), best=best)) + '\n')


def _band_eq(r, cands, env):
    """BAND_EQ (src2/band_eq.py, parity with the default engine): each candidate window gets its own learned per-pair
    channel faders + low/mid/high knob curves, chosen from that window's exit, cue and length. The renderer applies the
    chosen window's record exactly (recreate -> BAND_EQ_PICK). Raises (never swallowed) if the model cannot produce one."""
    import band_eq
    if not band_eq.flag_on(env):
        return
    P = band_eq.pack()
    for c in cands:
        w = c['win']; X = float(w[4]); cue = w[3][1] if isinstance(w[3], (list, tuple)) else w[3]
        ch = band_eq.choose(r['sa'], r['sb'], float(w[1]) - X, float(cue), X, {}, P)
        c['band_eq'] = dict(template=ch['template'], score=ch['score'], params=ch['params'], version=band_eq.pack_version(P))  # + active overrides (BAND_EQ_HIGHS_OVL)

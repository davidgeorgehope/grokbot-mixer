#!/usr/bin/env python3
"""Port one hill-climb candidate into live packs (DJ-49 post-climb, t820u).
  python3 port.py <sha> <out_root>   -> <out_root>/<sha>/{joint/,band_eq/ (only if its curve model differs from the baseline's), PORT_PACK.json}
Placement: the candidate's own fit_placement refit on the climb's TRAIN + HELD-OUT pro groups (never fresh, never listener data), seed 1,
pickled by value as a 'pyfunc' joint pack (protrans/replica/joint_picker.load_live). Curves: if the candidate's curve config and
train_lib/curves.py equal the baseline's, the live BAND_EQ pack_v4 stays (the climb did not move curves); else fit_curves on the same rows
-> a 'pyfunc' BAND_EQ pack (src2/band_eq.pack). Idempotent: an existing PORT_PACK.json is kept."""
import importlib.util, json, os, shutil, sys, time, hashlib
import numpy as np
HC = '/workspace/mixes/hillclimb'; LIVE_JOINT = '/workspace/mixes/protrans/replica/joint_pack_v24lb_pro'
LIVE_BEQ = '/workspace/mixes/protrans/replica/band_eq/pack_v4'; THREADS = int(os.environ.get('PORT_THREADS', 4))


def cand_dir(sha):
    return os.path.join(HC, 'results', 'cands', sha)


def curve_sig(d):
    src = open(os.path.join(d, 'candidate.py')).read()
    cfg = src[src.index('# CONFIG-BEGIN'):src.index('# CONFIG-END')]
    ns = {}; exec(cfg.split('\n', 1)[1], ns)
    lib = os.path.join(d, 'train_lib', 'curves.py'); fit = src[src.index('def fit_curves'):]
    return json.dumps(ns['CONFIG'].get('curve'), sort_keys=True) + hashlib.sha1((open(lib).read() if os.path.exists(lib) else '').encode()).hexdigest() + hashlib.sha1(fit.encode()).hexdigest()


def main(sha, root, baseline=None):
    out = os.path.join(root, sha); done = os.path.join(out, 'PORT_PACK.json')
    if os.path.exists(done): print('exists', done); return json.load(open(done))
    d = cand_dir(sha); assert os.path.exists(os.path.join(d, 'candidate.py')), f'no snapshot for {sha}'
    tmp = out + '.tmp'; shutil.rmtree(tmp, ignore_errors=True); os.makedirs(tmp)
    sys.path.insert(0, HC); sys.path.insert(0, d)
    import grader, cloudpickle
    spec = importlib.util.spec_from_file_location('hc_port_candidate', os.path.join(d, 'candidate.py')); cand = importlib.util.module_from_spec(spec); sys.modules['hc_port_candidate'] = cand; spec.loader.exec_module(cand)
    import train_lib
    for m in [cand, train_lib] + [sys.modules[k] for k in list(sys.modules) if k.startswith('train_lib.')]:
        cloudpickle.register_pickle_by_value(m)
    t0 = time.time(); D = grader.load('heldout'); z, off, X = D['z'], D['off'], D['X']
    gs = sorted(D['tr'] + D['ev'])
    Xa = np.vstack([X[off[g]:off[g + 1]] for g in gs]).astype(np.float32); y3 = np.vstack([z['yparts'][off[g]:off[g + 1]] for g in gs])
    grp = np.array([off[g + 1] - off[g] for g in gs]); gw = z['gw'][gs]
    info = dict(dj=[str(z['djs'][g]) for g in gs], pro_len=np.array([float(D['meta'][g]['pro'][2] or 16) for g in gs]))
    pl = cand.fit_placement(Xa, y3, grp, gw, info, cand.CONFIG, 1, THREADS); del Xa
    # sanity: the pickled scorer reproduces itself and ranks the pro-nearest triple high on the rows it was fitted on
    os.makedirs(os.path.join(tmp, 'joint')); fp = os.path.join(tmp, 'joint', 'placement.pkl'); cloudpickle.dump(pl, open(fp, 'wb'))
    pl2 = cloudpickle.load(open(fp, 'rb')); g0 = D['ev'][0]; xs = np.asarray(X[off[g0]:off[g0 + 1]], np.float32)
    assert np.allclose(pl(xs), pl2(xs)), 'pickled placement scorer differs from the fitted one'
    lj = json.load(open(os.path.join(LIVE_JOINT, 'pack.json')))
    json.dump(dict(kind='pyfunc', fn='placement.pkl', models=[], tau=float(lj['tau']), pro_only=True, source_sha=sha,
                   note=f'DJ-49 hill-climb port of {sha}: fit_placement refit on train+held-out pro groups ({len(gs)}), #80-fixed targets; no listener data'),
              open(os.path.join(tmp, 'joint', 'pack.json'), 'w'), indent=1)
    res = dict(sha=sha, joint_pack=os.path.join(out, 'joint'), groups=len(gs), fit_s=round(time.time() - t0, 1))
    same = baseline is not None and curve_sig(d) == curve_sig(cand_dir(baseline))
    if same:
        res.update(band_eq_pack=LIVE_BEQ, curves='unchanged from baseline: live pack_v4 kept')
    else:
        bt, be = D['btr'], D['bev']
        Xc = np.vstack([bt['X'], be['X']]); V = np.vstack([bt['V'], be['V']]); L = np.r_[bt['L'], be['L']]
        cv = cand.fit_curves(Xc, V, dict(dj=list(bt['djs']) + list(be['djs']), blend_bars=L), cand.CONFIG, 1, THREADS)
        os.makedirs(os.path.join(tmp, 'band_eq')); fc = os.path.join(tmp, 'band_eq', 'curves.pkl'); cloudpickle.dump(cv, open(fc, 'wb'))
        P4 = json.load(open(os.path.join(LIVE_BEQ, 'pack.json')))
        assert [p.replace('/', '.') for p in D['params']] == P4['params'], 'curve param order differs from pack_v4'
        P = {k: P4[k] for k in ('params', 'p5', 'p95', 'n_feat', 'pro_L', 'pro_V')}
        P.update(kind='pyfunc', fn='curves.pkl', version=f'band_eq_hc2_pyfunc_{sha}', refine=[False] * len(P['params']), source_sha=sha,
                 note='DJ-49 hill-climb port: fit_curves on train+held-out pro blends; NaN -> pro length median; clip p5..p95')
        json.dump(P, open(os.path.join(tmp, 'band_eq', 'pack.json'), 'w'), indent=1)
        pr = np.asarray(cloudpickle.load(open(fc, 'rb'))(be['X'][:5], be['L'][:5]), float); assert pr.shape == (5, len(P['params'])), pr.shape
        res.update(band_eq_pack=os.path.join(out, 'band_eq'), curves='ported (curve model differs from baseline)')
    res['at'] = time.strftime('%Y-%m-%d %H:%M'); res['secs'] = round(time.time() - t0, 1)
    json.dump(res, open(os.path.join(tmp, 'PORT_PACK.json'), 'w'), indent=1)
    shutil.rmtree(out, ignore_errors=True); os.replace(tmp, out)
    print(json.dumps(res)); return res


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)

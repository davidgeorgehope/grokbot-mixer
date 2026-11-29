#!/usr/bin/env python3
"""Decision-level length mix + placement for a joint pack, vs the live r1 pack.
Usage: python3 measure_prefs_v24.py [work_dir] [pack_dir]
  work_dir defaults to joint_work_v24; pack_dir to work_dir/../joint_pack_v24 or models_v24.
No renders. Locked holdout is not opened. Dev27 is in-sample for a pack trained on all dev."""
import collections, glob, gzip, json, os, sys
import numpy as np
H = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [H, os.path.join(H, '..'), '/workspace/mixes/src2']
import joint_picker as J
import lightgbm as lgb

def bucket(x):
    x = float(x or 16)
    return 8 if x <= 11 else 16 if x <= 23 else 32

def load_models(src):
    if os.path.isdir(src) and os.path.exists(os.path.join(src, 'pack.json')):
        meta = json.load(open(os.path.join(src, 'pack.json')))
        return [lgb.Booster(model_str=gzip.open(os.path.join(src, n), 'rt').read()) for n in meta['models']], meta
    files = sorted(glob.glob(os.path.join(src, 'm*.txt.gz'))) or sorted(glob.glob(os.path.join(src, 'm*.lgb.gz')))
    return [lgb.Booster(model_str=gzip.open(f, 'rt').read()) for f in files], dict(note=src, models=[os.path.basename(f) for f in files])

def top(S, T, price=None):
    if price:
        S = S - np.array([price.get(int(t['win'][4]), 0.0) for t in T])
    return int(np.argmax(S))

def err_of(pro, w):
    if not pro or pro[0] is None:
        return None
    e, ib, X = int(w[1]), int(w[3]), int(w[4])
    ex, cu = e - X + 1, ib + 1
    return abs(ex - pro[0]), abs(cu - pro[1]), abs(X - bucket(pro[2]))

def summarize(meta, picks, ids=None):
    xs, e_exit, e_cue, e_place, hit = collections.Counter(), [], [], [], []
    n = 0
    for i, m in enumerate(meta):
        if ids is not None and m['id'] not in ids:
            continue
        if m['set'] == 'pref':
            continue
        w = picks[i]; n += 1
        xs[bucket(w[4])] += 1
        er = err_of(m.get('pro'), w)
        if er:
            e_exit.append(er[0]); e_cue.append(er[1]); e_place.append(er[0] + er[1])
            hit.append(int(bucket(w[4]) == bucket(m['pro'][2])))
    share = {str(k): round(xs[k] / max(n, 1), 3) for k in (8, 16, 32)}
    return dict(n=n, len_mix=share, counts={str(k): xs[k] for k in (8, 16, 32)},
                exit_err=round(float(np.mean(e_exit)), 2) if e_exit else None,
                cue_err=round(float(np.mean(e_cue)), 2) if e_cue else None,
                place=round(float(np.mean(e_place)), 2) if e_place else None,
                len_hit=round(float(np.mean(hit)), 3) if hit else None)

def score_pack(ms, z, off, meta, price=None):
    picks = []
    for g, m in enumerate(meta):
        S = J.ens_scores(ms, z['X'][off[g]:off[g + 1]])
        k = top(S, m['T'], price)
        picks.append(m['T'][k]['win'])
    return picks

def id_sets(meta, work):
    out = {
        'fresh100': [m['id'] for m in meta if m['set'] == 'fresh'],
        'official33': [m['id'] for m in meta if m['set'] == 'protrans'],
    }
    p27 = os.path.join(H, 'nightly_1125_work/profade_fit/dev27_pairs.json')
    if os.path.exists(p27):
        out['dev27'] = [p['id'] if isinstance(p, dict) else p for p in json.load(open(p27))]
    p18 = os.path.join(H, 'gate_ckpt/n1127f_joint_r1fix.jsonl')
    if os.path.exists(p18):
        out['fresh18'] = [json.loads(l)['id'] for l in open(p18)]
    return out

def pro_share(meta, ids):
    xs = collections.Counter(bucket(m['pro'][2]) for m in meta if m['id'] in ids and m.get('pro') and m['pro'][2] is not None)
    n = sum(xs.values()) or 1
    return {str(k): round(xs[k] / n, 3) for k in (8, 16, 32)}, n

def pref_check(meta, picks):
    rows = []
    for i, m in enumerate(meta):
        if m['set'] != 'pref':
            continue
        w = picks[i]; want = bucket(m['pro'][2])
        rows.append(dict(id=m['id'], kind=m.get('pref_kind'), strength=m.get('pref_strength'),
                         want_X=int(m['pro'][2]) if m['pro'][2] else None, got_X=int(w[4]),
                         length_match=bucket(w[4]) == want, win=w))
    return rows

def main():
    work = sys.argv[1] if len(sys.argv) > 1 else os.path.join(H, 'joint_work_v24')
    pack = sys.argv[2] if len(sys.argv) > 2 else os.path.join(H, 'joint_pack_v24')
    if not os.path.isdir(pack) or not (os.path.exists(os.path.join(pack, 'pack.json')) or glob.glob(os.path.join(pack, 'm*.txt.gz'))):
        pack = os.path.join(work, 'models_v24')
    live = os.path.join(H, 'joint_pack')
    z, off = J._load(work)
    meta = json.load(open(os.path.join(work, 'meta.json')))
    sets = id_sets(meta, work)
    ms_new, meta_new = load_models(pack)
    ms_live, meta_live = load_models(live)
    price_new = {int(k): float(v) for k, v in (meta_new.get('len_price') or {}).items()} or None
    price_live = {int(k): float(v) for k, v in (meta_live.get('len_price') or {}).items()} or None
    picks_new = score_pack(ms_new, z, off, meta, price_new)
    picks_live = score_pack(ms_live, z, off, meta, price_live)
    res = dict(work=work, pack=pack, live=live, note=meta_new.get('note'), sets={})
    for name, ids in sets.items():
        idset = set(ids)
        res['sets'][name] = dict(
            pro=pro_share(meta, idset)[0],
            live=summarize(meta, picks_live, idset),
            new=summarize(meta, picks_new, idset),
        )
    res['pref_self'] = dict(live=pref_check(meta, picks_live), new=pref_check(meta, picks_new))
    outp = os.path.join(work, 'measure_prefs_v24.json')
    json.dump(res, open(outp, 'w'), indent=1)
    print(json.dumps(res, indent=1))
    return res

if __name__ == '__main__':
    main()

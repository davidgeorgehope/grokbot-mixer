#!/usr/bin/env python3
"""Side-by-side of default / nf0 (no-fallback) / vf (+render-verify) / lbv (+length-balanced retrain) / lbpv (+refit price) on dev-27 + fresh 18."""
import json, os, sys, collections
import numpy as np
H = os.path.dirname(os.path.abspath(__file__)); R = os.path.dirname(H)
def dev(tag): return json.load(open(f'{H}/measure_dev27_sx_{tag}.json')) if tag != 'default' else json.load(open(f'{H}/measure_dev27_base27.json'))
def fresh(tag):
    p = f'{R}/gate_ckpt/n1128f_{tag}.jsonl' if tag != 'default' else f'{R}/gate_ckpt/n1126f_rgdef.jsonl'
    return {json.loads(l)['id']: json.loads(l) for l in open(p)} if os.path.exists(p) else {}
def ci(d):
    rng = np.random.RandomState(1); d = np.array(d); b = [d[rng.randint(0, len(d), len(d))].mean() for _ in range(2000)]
    return [round(float(d.mean()), 2), round(float(np.percentile(b, 2.5)), 2), round(float(np.percentile(b, 97.5)), 2)]
out = {}; D0 = dev('default'); rb = {r['id']: r for r in D0['rows'] if 'v1' in r}; F0 = fresh('default')
hf0 = {i for i, r in rb.items() if r['hc']['hard_fail']}; fhf0 = {i for i, r in F0.items() if (r.get('hard') or {}).get('hard_fail')}
for tag in ('default', 'nf0', 'vf', 'lbv', 'lbpv'):
    try: d = dev(tag)
    except Exception: continue
    rows = {r['id']: r for r in d['rows'] if 'v1' in r}; ids = sorted(set(rows) & set(rb)); picks = d.get('picks') or {}
    L = collections.Counter((picks.get(i, {}).get('win') or [0, 0, 0, 0, 16])[4] for i in ids)
    hf = {i for i in ids if rows[i]['hc']['hard_fail']}
    jv = [(i[-8:], (picks[i].get('rg') or {}).get('joint_verify')) for i in ids if (picks.get(i, {}).get('rg') or {}).get('joint_verify')]
    o = dict(dev27=dict(n=len(ids), v1=round(float(np.mean([rows[i]['v1'] for i in ids])), 2), v2=round(float(np.mean([rows[i]['v2'] for i in ids])), 2),
                        dv1=ci([rows[i]['v1'] - rb[i]['v1'] for i in ids]), dv2=ci([rows[i]['v2'] - rb[i]['v2'] for i in ids]),
                        hard_fails=len(hf), hf_ids=sorted(i[-24:] for i in hf), new_hf=sorted(i[-24:] for i in hf - hf0),
                        len8=round(L[8] / len(ids), 2), len16=round(L[16] / len(ids), 2), len32=round(L[32] / len(ids), 2),
                        verify_replaced=[i for i, j in jv if j.get('replaced_by')], verify_all_failed=[i for i, j in jv if j.get('all_failed')]))
    f = fresh(tag)
    if f:
        fids = sorted(set(f) & set(F0)); fh = {i for i in fids if (f[i].get('hard') or {}).get('hard_fail')}
        FL = collections.Counter((f[i].get('win') or [0, 0, 0, 0, 16])[4] for i in fids)
        er = lambda k: round(float(np.mean([f[i]['err'][k] for i in fids if f[i].get('err') and f[i]['err'].get(k) is not None])), 1)
        o['fresh18'] = dict(n=len(fids), hard_fails=len(fh), hf_ids=sorted(i[-2:] for i in fh), new_hf=sorted(i[-2:] for i in fh - fhf0),
                            len8=round(FL[8] / len(fids), 2), len16=round(FL[16] / len(fids), 2), len32=round(FL[32] / len(fids), 2),
                            pro_err=dict(exit=er('exit'), cue=er('cue'), overlap=er('overlap')))
    out[tag] = o
print(json.dumps(out, indent=1)); json.dump(out, open(f'{H}/verify_summary.json', 'w'), indent=1)

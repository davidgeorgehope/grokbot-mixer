#!/usr/bin/env python3
"""Compare VOC_LEARNED off vs on on official dev27 (measure_sx) and fresh18 (eval_gate)."""
import json, os, sys
import numpy as np
H = '/workspace/mixes/protrans/replica'
sys.path.insert(0, H); sys.path.insert(0, os.path.dirname(H))
import picker_1119 as P

FEAT = '/workspace/mixes/protrans/corpus_v2/features'
OUT = '/workspace/mixes/protrans/results/voc_overlap_eval_1129.json'

def load_dev(tag):
    d = json.load(open(os.path.join(H, 'joint_work', f'measure_dev27_sx_{tag}.json')))
    rows = {r['id']: r for r in d['rows']}
    picks = d['picks']
    out = {}
    for i, r in rows.items():
        pk = picks.get(i) or {}
        w = pk.get('win') or (pk.get('rg') or {}).get('final_win') or r.get('win')
        if isinstance(w, dict):
            w = w.get('win')
        hc = r.get('hc') or {}
        out[i] = dict(v1=r.get('v1'), v2=r.get('v2'),
                      hf=bool(hc.get('hard_fail')), clash=bool(hc.get('beat_clash')),
                      hole=bool(hc.get('bass_hole')), pump=bool(hc.get('pumping')),
                      lows_hole_flag=bool(r.get('lows_hole_flag')),
                      win=list(w) if w else None, fam=r.get('fam') or pk.get('fam'),
                      meta=r.get('meta'), error=pk.get('error') or r.get('error'))
    return out, d.get('summary')

def load_fresh(tag):
    p = os.path.join(H, 'gate_ckpt', tag + '.jsonl')
    out = {}
    for l in open(p):
        r = json.loads(l)
        if r.get('error'):
            out[r['id']] = dict(error=r['error']); continue
        h = r.get('hard') or {}
        out[r['id']] = dict(hf=bool(h.get('hard_fail')), clash=bool(h.get('beat_clash')),
                            hole=bool(h.get('bass_hole')), pump=bool(h.get('pumping')),
                            exit_err=(r.get('err') or {}).get('exit'),
                            cue_err=(r.get('err') or {}).get('cue'),
                            place=((r.get('err') or {}).get('exit') or 0) + ((r.get('err') or {}).get('cue') or 0),
                            fade_err=(r.get('fade_err') or {}).get('mean') if isinstance(r.get('fade_err'), dict) else r.get('fade_err'),
                            win=r.get('win'), fam=r.get('fam'), meta=r.get('meta'), mp3=r.get('mp3'))
    return out

def place_dev(rows):
    import ridegate_live as R
    built = {r['id']: r for r in R.load_all_built() if r['set'] in ('dev', 'fresh', 'protrans')}
    for i, r in rows.items():
        b = built.get(i)
        w = r.get('win')
        if not b or not w or r.get('error'):
            r['place'] = r['exit_err'] = r['cue_err'] = None
            continue
        X = int(w[4]); ex, cu = int(w[1]) - X + 1, int(w[3]) + 1
        ee = P.acc_err(ex, b['pro_out'], P.bnd_a(b['sa']))
        ce = P.acc_err(cu, b['pro_in'], P.bnd_b(b['sb']))
        r['exit_err'], r['cue_err'], r['place'] = ee, ce, ee + ce

def summ(rows, keys=('v1','v2','place','exit_err','cue_err','fade_err')):
    ids = [i for i,r in rows.items() if not r.get('error')]
    o = dict(n=len(ids), n_err=sum(1 for r in rows.values() if r.get('error')),
             hf=sum(bool(rows[i].get('hf')) for i in ids),
             clash=sum(bool(rows[i].get('clash')) for i in ids),
             hole=sum(bool(rows[i].get('hole')) for i in ids),
             pump=sum(bool(rows[i].get('pump')) for i in ids),
             hf_ids=[i for i in ids if rows[i].get('hf')])
    for k in keys:
        xs = [rows[i][k] for i in ids if rows[i].get(k) is not None]
        o[k] = None if not xs else round(float(np.mean(xs)), 2)
    return o

def pair_cmp(base, learned):
    ids = sorted(set(base) & set(learned))
    ids = [i for i in ids if not base[i].get('error') and not learned[i].get('error')]
    changed = [i for i in ids if base[i].get('win') != learned[i].get('win')]
    new_hf = [i for i in ids if learned[i].get('hf') and not base[i].get('hf')]
    fixed_hf = [i for i in ids if base[i].get('hf') and not learned[i].get('hf')]
    new_flags = {k: [i for i in ids if learned[i].get(k) and not base[i].get(k)]
                 for k in ('clash','hole','pump','lows_hole_flag')}
    d = {}
    for k in ('v1','v2','place','exit_err','cue_err','fade_err'):
        xs = [(learned[i][k] - base[i][k]) for i in ids if base[i].get(k) is not None and learned[i].get(k) is not None]
        d[k+'_delta'] = None if not xs else round(float(np.mean(xs)), 2)
    d.update(dict(n=len(ids), changed=len(changed), changed_ids=changed,
                  new_hf=new_hf, fixed_hf=fixed_hf, new_flags=new_flags,
                  base=summ(base), learned=summ(learned)))
    return d

def main():
    out = {'dev27': {}, 'fresh18': {}}
    db, _ = load_dev('vocbase'); dl, _ = load_dev('voclearn')
    jb, _ = load_dev('vocbasej'); jl, _ = load_dev('voclearnj')
    for rows in (db, dl, jb, jl):
        place_dev(rows)
    out['dev27']['default'] = pair_cmp(db, dl)
    out['dev27']['joint'] = pair_cmp(jb, jl)
    fb, fl = load_fresh('vocf_def'), load_fresh('vocf_learn')
    jb2, jl2 = load_fresh('vocf_j'), load_fresh('vocf_jL')
    out['fresh18']['default'] = pair_cmp(fb, fl)
    out['fresh18']['joint'] = pair_cmp(jb2, jl2)
    json.dump(out, open(OUT, 'w'), indent=2)
    print(json.dumps(out, indent=2))
    print('wrote', OUT)

if __name__ == '__main__':
    main()

import json,sys,numpy as np
D='/workspace/mixes/protrans/research_1203/eval_lows_stab/'
def hcf(r):
    h=r.get('hc') or {}; return bool(h.get('hard_fail'))
def sel_small(base,cands):
    ok=[r for r in cands if 'error' not in r and not (r.get('lows_hole_flag') or (r.get('hc') or {}).get('hard_fail') or (r.get('hc') or {}).get('bass_hole') or (r.get('hc') or {}).get('pumping') or (r.get('hc') or {}).get('beat_clash'))]
    return min(ok,key=lambda r:(r['_move'],r['lows_hole'])) if ok else None
out={}
for eng in 'dj':
    d=json.load(open(D+f'lows_stab_{eng}.json'))
    for variant in ('minhole','smallest'):
        rows=[]
        for i in d['triggered']:
            b=d['base'][i]
            f=d['final'][i] if variant=='minhole' else (sel_small(b,d['all_cands'][i]) or b)
            rows.append((i,b,f))
        def m(k,sub=None):
            xs=[(sub(b),sub(f)) for i,b,f in rows if sub(b) is not None and sub(f) is not None]
            return xs
        res=dict(n=len(rows))
        for name,fn in (('v1',lambda r:r.get('v1')),('v2',lambda r:r.get('v2')),('Scol',lambda r:(r.get('spec') or {}).get('Scol')),('Scty',lambda r:(r.get('spec') or {}).get('Scty')),('bass_stem',lambda r:r.get('bass_stem')),('lows_hole',lambda r:r.get('lows_hole')),('pump_db',lambda r:(r.get('hc') or {}).get('pump_db'))):
            xs=m(name,fn)
            res[name]=dict(base=round(float(np.mean([a for a,_ in xs])),2),new=round(float(np.mean([b for _,b in xs])),2),better=sum(b>a+0.25 for a,b in xs),worse=sum(b<a-0.25 for a,b in xs),n=len(xs))
        res['hard_fail']=dict(base=sum(hcf(b) for _,b,_ in rows),new=sum(hcf(f) for *_,f in rows))
        res['holeflag']=dict(base=sum(bool(b.get('lows_hole_flag')) for _,b,_ in rows),new=sum(bool(f.get('lows_hole_flag')) for *_,f in rows))
        res['moved']=sum(list(b['win'])!=list(f['win']) for _,b,f in rows)
        res['per_pair']=[(i[-14:],list(b['win']),list(f['win']),b.get('v1'),f.get('v1'),b.get('v2'),f.get('v2'),(b.get('spec') or {}).get('Scol'),(f.get('spec') or {}).get('Scol'),b['lows_hole'],f['lows_hole'],hcf(b),hcf(f)) for i,b,f in rows]
        out[f'{eng}_{variant}']=res
json.dump(out,open(D+'compare_lows_stab.json','w'),indent=1,default=str)
for k,v in out.items():
    print(k,{a:b for a,b in v.items() if a!='per_pair'})
    for p in v['per_pair']: print('   ',p)

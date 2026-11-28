#!/usr/bin/env python3
"""SECTION_EXIT vs current default on dev-27 and the 18-pair fresh ukf mix: official v1/v2, hard fails, NEW hard fails,
option usage vs pro rate (flag anything above the pro rate), and which picks changed."""
import json, os, sys, collections
import numpy as np
H=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,H); sys.path.insert(0,'/workspace/mixes/src2'); sys.path.insert(0,os.path.join(H,'..'))
import section_exit as SX
PIN='/workspace/mixes/src2_pin_n1121/st'
R=SX.rates(); PRO=R['section_exit_rate']
def sec_of_yt(yt):
    for p in (f'{PIN}/{yt}.sections.json',f'/workspace/mixes/src2/st/{yt}.sections.json'):
        if os.path.exists(p): return json.load(open(p))
def emin(S,X):
    emax=(S['music_end']//16)*16; e=max(96-X,int((emax)*0.5)); e+=(-e)%16; return min(e,emax)
def uses_option(win,S):
    if not win or S is None: return False
    kind,e,p,ib,X=win
    return kind=='n' and e in SX.exit_ends(S,X,0,10**6) and e<emin(S,X)   # a window the old play-floor rule forbids
def usage(picks,secs):
    n=sum(1 for i in picks if secs.get(i) is not None and picks[i]); k=sum(uses_option(picks[i],secs.get(i)) for i in picks)
    return dict(n=n,uses=int(k),rate=round(k/max(1,n),3),pro_rate=PRO,above_pro=bool(k/max(1,n)>PRO+1e-9))
def ci(d,seed=1):
    d=np.asarray(d,float); rng=np.random.RandomState(seed); bs=[d[rng.randint(0,len(d),len(d))].mean() for _ in range(2000)]
    return [round(float(d.mean()),2),round(float(np.percentile(bs,2.5)),2),round(float(np.percentile(bs,97.5)),2)]
out={}
# dev-27
b=json.load(open(os.path.join(H,'joint_work/measure_dev27_base27.json')))
sp=os.path.join(H,'joint_work/measure_dev27_sx_r1.json')
if os.path.exists(sp):
    a=json.load(open(sp)); import measure_bass_wait_1128 as M
    ayt={p['id']:p['a']['yt'] for p in M.DEV_PAIRS}; secs={i:sec_of_yt(y) for i,y in ayt.items()}
    rb={r['id']:r for r in b['rows'] if 'v1' in r}; ra={r['id']:r for r in a['rows'] if 'v1' in r}; ids=sorted(set(rb)&set(ra))
    pb={i:(b['picks'][i].get('win')) for i in ids}; pa={i:(a['picks'][i].get('win')) for i in ids}
    hfb=[i for i in ids if rb[i]['hc']['hard_fail']]; hfa=[i for i in ids if ra[i]['hc']['hard_fail']]
    out['dev27']=dict(n=len(ids),v1=dict(default=round(np.mean([rb[i]['v1'] for i in ids]),2),sx=round(np.mean([ra[i]['v1'] for i in ids]),2),delta_ci=ci([ra[i]['v1']-rb[i]['v1'] for i in ids])),
        v2=dict(default=round(np.mean([rb[i]['v2'] for i in ids]),2),sx=round(np.mean([ra[i]['v2'] for i in ids]),2),delta_ci=ci([ra[i]['v2']-rb[i]['v2'] for i in ids])),
        hard_fails=dict(default=len(hfb),sx=len(hfa),new=[i for i in hfa if i not in hfb],cleared=[i for i in hfb if i not in hfa]),
        changed=[dict(id=i,default=pb[i],sx=pa[i],v1=[rb[i]['v1'],ra[i]['v1']],v2=[rb[i]['v2'],ra[i]['v2']]) for i in ids if pb[i]!=pa[i]],
        usage_default=usage(pb,secs),usage_sx=usage(pa,secs))
# fresh
fb=os.path.join(H,'gate_ckpt/n1126f_rgdef.jsonl'); fa=os.path.join(H,'gate_ckpt/n1128f_sx_r1.jsonl')
if os.path.exists(fa):
    rb={json.loads(l)['id']:json.loads(l) for l in open(fb)}; ra={json.loads(l)['id']:json.loads(l) for l in open(fa)}; ids=sorted(set(rb)&set(ra))
    secs={}
    for i in ids:
        p=f'/workspace/mixes/protrans/corpus_v2/features/{i}.json'
        secs[i]=json.load(open(p))['track_a']['sections'] if os.path.exists(p) else None
    g=lambda r:bool((r.get('hard') or {}).get('hard_fail'))
    hfb=[i for i in ids if g(rb[i])]; hfa=[i for i in ids if g(ra[i])]
    out['fresh18']=dict(n=len(ids),hard_fails=dict(default=len(hfb),sx=len(hfa),new=[i for i in hfa if i not in hfb],cleared=[i for i in hfb if i not in hfa]),
        changed=[dict(id=i,default=rb[i].get('win'),sx=ra[i].get('win')) for i in ids if rb[i].get('win')!=ra[i].get('win')],
        usage_default=usage({i:rb[i].get('win') for i in ids},secs),usage_sx=usage({i:ra[i].get('win') for i in ids},secs))
try:  # pro pass (protrans/pro_pass_hook.py)
    sys.path.insert(0,os.path.join(H,'..')); import pro_pass_hook
    _dev={'default':b,'sx':a} if 'a' in dir() and 'b' in dir() and isinstance(a,dict) and 'picks' in a else None
    _fr={'default':rb,'sx':ra} if os.path.exists(fa) else None
    out['pro_pass']=pro_pass_hook.for_compare(dev=_dev,fresh=_fr); pro_pass_hook.write_md(out['pro_pass'],os.path.join(H,'sectexit/compare_sx_pro_pass.md'))
except Exception as _e: out['pro_pass']={'error':repr(_e)}
json.dump(out,open(os.path.join(H,'sectexit/compare_sx.json'),'w'),indent=1,default=str); print(json.dumps(out,indent=1,default=str))

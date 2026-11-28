#!/usr/bin/env python3
"""DATA_LIMITS eval (2026-11-28): default vs SECTION_EXIT vs SECTION_EXIT+DATA_LIMITS on dev-27 and the 18-pair fresh ukf mix.
Reports official v1/v2 with a paired bootstrap CI (dev; fresh has no official score, it reports pro-error and fade_err),
hard fails and NEW hard fails vs default, length mix vs pro, style (structure) mix vs pro, and option usage vs pro with every
option above its pro rate flagged (the listener 11-28: no option overused). Writes datalimits/compare_dl.json."""
import json, os, sys, collections
import numpy as np
H=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[H,'/workspace/mixes/src2',os.path.join(H,'..')]
import section_exit as SX, data_limits as DL
PIN='/workspace/mixes/src2_pin_n1121/st'; P=DL.pro()
def sec(yt):
    for p in (f'{PIN}/{yt}.sections.json',f'/workspace/mixes/src2/st/{yt}.sections.json'):
        if os.path.exists(p): return json.load(open(p))
def emin(S,X):
    emax=(S['music_end']//16)*16; e=max(96-X,int(emax*0.5)); e+=(-e)%16; return min(e,emax)
def kinds(w,sa,sb):
    """structure labels of one pick, defined exactly as the pro tables (pro_limits_stats.py / pro_exit_stats.py)"""
    k,e,p,ib,X=w; e=int(e); X=int(X); ib=int(ib); me=sa.get('music_end') or sa['n_bars']
    skip=me-e; at=ib+(16 if k in('lb','ab') else X)
    return dict(len=str(min(DL.JOINT_XS,key=lambda g:abs(g-X))),tail=skip<16,outro=e>=(sa.get('outro_start') or sa['n_bars']),
                land=abs(at-(sb.get('drop1') or 0))<=8,sect_exit=k=='n' and e in SX.exit_ends(sa,X,0,10**6) and e<emin(sa,X),loop=k!='n')
PRO=dict(tail=P['skip_all']['0'],outro=P['outro_rate'],land=P['land_rate'],sect_exit=SX.rate(),loop=None,**{f'len{x}':P['len_all'][str(x)] for x in DL.JOINT_XS})  # length share over 8/16/24/32 (joint picker keeps its own 8)
def usage(picks,secs):
    c=collections.Counter(); n=0
    for i,w in picks.items():
        sa,sb=secs.get(i,(None,None))
        if not w or sa is None or sb is None: continue
        n+=1; kk=kinds(w,sa,sb); c['len'+kk['len']]+=1
        for t in ('tail','outro','land','sect_exit','loop'): c[t]+=int(kk[t])
    out={}
    for t in PRO:
        r=c[t]/max(1,n); pr=PRO[t]
        out[t]=dict(rate=round(r,3),pro=None if pr is None else round(pr,3),above_pro=bool(pr is not None and r>pr+1e-9))
    return dict(n=n,options=out,flagged=[t for t in out if out[t]['above_pro']])
def ci(d,seed=1):
    d=np.asarray(d,float); rng=np.random.RandomState(seed); bs=[d[rng.randint(0,len(d),len(d))].mean() for _ in range(2000)]
    return dict(mean=round(float(d.mean()),2),lo=round(float(np.percentile(bs,2.5)),2),hi=round(float(np.percentile(bs,97.5)),2))
DEV=dict(default='joint_work/measure_dev27_base27.json',sx='joint_work/measure_dev27_sx_r1.json',sxdl='joint_work/measure_dev27_sx_dl1.json',
         joint='joint_work/measure_dev27_sx_nf0.json',joint_legacyfb='joint_work/measure_dev27_sx_j0.json',joint_sx='joint_work/measure_dev27_sx_j1.json',joint_sx_dl='joint_work/measure_dev27_sx_j2.json')
BASE_OF=dict(joint_legacyfb='default',sx='default',sxdl='default',joint='default',joint_sx='joint',joint_sx_dl='joint')   # ship-it per engine: default arms vs default, joint arms vs plain joint (also vs default)
FR=dict(default='gate_ckpt/n1126f_rgdef.jsonl',sx='gate_ckpt/n1128f_sx_r1.jsonl',sxdl='gate_ckpt/n1128f_dl1.jsonl',joint='gate_ckpt/n1128f_nf0.jsonl',joint_sx='gate_ckpt/n1128f_j1.jsonl',joint_sx_dl='gate_ckpt/n1128f_j2.jsonl')
out={}
DEV_PAIRS=json.load(open('/workspace/mixes/protrans/replica/nightly_1125_work/profade_fit/dev27_pairs.json'))  # same list measure_bass_wait_1128 uses
dsec={p['id']:(sec(p['a']['yt']),sec(p['b']['yt'])) for p in DEV_PAIRS}
arms={k:json.load(open(os.path.join(H,v))) for k,v in DEV.items() if os.path.exists(os.path.join(H,v))}
rows={k:{r['id']:r for r in a['rows'] if 'v1' in r} for k,a in arms.items()}
if 'default' in rows:
    d=dict()
    ids=sorted(set.intersection(*[set(r) for r in rows.values()]))
    for k in rows:
        ids=sorted(set(rows[k])&set(rows['default']))
        bk=BASE_OF.get(k,'default'); bk=bk if bk in rows else 'default'; hf0={i for i in ids if rows[bk][i]['hc']['hard_fail']} if all(i in rows[bk] for i in ids) else set()
        R=rows[k]; picks={i:arms[k]['picks'][i].get('win') for i in ids}; hf={i for i in ids if R[i]['hc']['hard_fail']}
        d[k]=dict(n=len(ids),v1=round(np.mean([R[i]['v1'] for i in ids]),2),v2=round(np.mean([R[i]['v2'] for i in ids]),2),
                  hard_fails=len(hf),new_hard_fails=sorted(hf-hf0),cleared=sorted(hf0-hf),usage=usage(picks,dsec))
        if k!='default':
            d[k]['baseline']=bk; Rb=rows[bk]; ib=[i for i in ids if i in Rb]
            d[k]['v1_delta_ci']=ci([R[i]['v1']-Rb[i]['v1'] for i in ib]); d[k]['v2_delta_ci']=ci([R[i]['v2']-Rb[i]['v2'] for i in ib])
            if bk!='default': d[k]['v1_delta_vs_default_ci']=ci([R[i]['v1']-rows['default'][i]['v1'] for i in ids]); d[k]['v2_delta_vs_default_ci']=ci([R[i]['v2']-rows['default'][i]['v2'] for i in ids])
            d[k]['changed']=[dict(id=i,base=arms[bk]['picks'][i].get('win'),arm=picks[i],v1=[Rb[i]['v1'],R[i]['v1']],v2=[Rb[i]['v2'],R[i]['v2']],
                                  hf=[i in hf0,i in hf]) for i in ib if picks[i]!=arms[bk]['picks'][i].get('win')]
    out['dev27']=d
if not os.path.exists(os.path.join(H,FR['joint'])): FR['joint']='gate_ckpt/n1128f_j0.jsonl'   # until nf0 (clean no-fallback joint, nofb-report-1128) exists: j0 fresh ran after the 09:58 switch = no-fallback
fr={k:{json.loads(l)['id']:json.loads(l) for l in open(os.path.join(H,v))} for k,v in FR.items() if os.path.exists(os.path.join(H,v))}
if 'default' in fr and len(fr)>1:
    ids=sorted(set(fr['default']))
    fsec={}
    for i in ids:
        p=f'/workspace/mixes/protrans/corpus_v2/features/{i}.json'
        if os.path.exists(p): j=json.load(open(p)); fsec[i]=(j['track_a']['sections'],j['track_b']['sections'])
    g=lambda r:bool((r.get('hard') or {}).get('hard_fail'))
    d={}
    for k,R in fr.items():
        ids=sorted(set(R)&set(fr['default'])); bk=BASE_OF.get(k,'default'); bk=bk if bk in fr else 'default'; hf0={i for i in ids if i in fr[bk] and g(fr[bk][i])}
        hf={i for i in ids if g(R[i])}; err=lambda f:[float((R[i].get('err') or {}).get(f) or 0) for i in ids]
        d[k]=dict(n=len(ids),hard_fails=len(hf),new_hard_fails=sorted(hf-hf0),cleared=sorted(hf0-hf),
                  pro_err=dict(exit=round(np.mean(err('exit')),2),cue=round(np.mean(err('cue')),2),overlap=round(np.mean(err('overlap')),2)),
                  fade_err=round(np.mean([float(R[i].get('fade_err') or 0) for i in ids]),2),usage=usage({i:R[i].get('win') for i in ids},fsec))
        if k!='default':
            ib=[i for i in ids if i in fr[bk]]; d[k]['baseline']=bk
            d[k]['changed']=[dict(id=i,base=fr[bk][i].get('win'),arm=R[i].get('win'),hf=[i in hf0,i in hf]) for i in ib if R[i].get('win')!=fr[bk][i].get('win')]
            d[k]['overlap_err_delta_ci']=ci([float((R[i].get('err') or {}).get('overlap') or 0)-float((fr[bk][i].get('err') or {}).get('overlap') or 0) for i in ib])
    out['fresh18']=d
# pro-pass (protrans/pro_pass.py, DJ-17): exit / cue / overlap distance to the pro's own decision on the same pair (+ shuffled-pair null), and the
# pro fail rate of every hard check, so a SUSPECT check is read as weak evidence. dev picks are windows (approx +-1 bar); fresh rows are rendered decisions.
sys.path.insert(0,'/workspace/mixes/protrans'); import pro_pass
def _hc(rowsd,key):
    c=collections.Counter()
    for r in rowsd.values():
        h=r.get(key) or {}
        for k in ('beat_clash','bass_hole','pumping','incoming_vanish'): c[k]+=int(bool(h.get(k)))
    return dict(c)
pp={}
if 'dev27' in out:
    pp['dev27']=pro_pass.report(arms={k:{i:dict(win=arms[k]['picks'][i].get('win')) for i in arms[k]['picks'] if i in rows[k]} for k in rows},
                                check_fails={k:v for k,v in _hc({i:r for i,r in rows['default'].items()},'hc').items()})
    pp['dev27']['hard_check_fails_by_arm']={k:_hc(rows[k],'hc') for k in rows}
if 'fresh18' in out:
    pp['fresh18']=pro_pass.report(arms={k:[r for r in R.values()] for k,R in fr.items()})
    pp['fresh18']['hard_check_fails_by_arm']={k:_hc(R,'hard') for k,R in fr.items()}
out['pro_pass']=pp
try:  # pro pass: every arm vs what the pros did on the same pairs + pro fail rate of each named hard check (protrans/pro_pass_hook.py)
    sys.path.insert(0,os.path.join(H,'..')); import pro_pass_hook
    out['pro_pass']=pro_pass_hook.for_compare(dev=arms,fresh=fr if 'fr' in dir() else None)
    pro_pass_hook.write_md(out['pro_pass'],os.path.join(H,'datalimits/compare_dl_pro_pass.md'))
except Exception as _e: out['pro_pass']={'error':repr(_e)}
json.dump(out,open(os.path.join(H,'datalimits/compare_dl.json'),'w'),indent=1,default=str); print(json.dumps(out,indent=1,default=str)[:6000])

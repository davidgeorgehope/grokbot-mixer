import json, os, sys
sys.path.insert(0,'/workspace/mixes/src2'); sys.path.insert(0,'/workspace/mixes/mix12')
os.chdir('/workspace/mixes/src2')
import repair as R, veto_windows as V, run_repair_r1c as C, plan_search as PS
T=json.load(open('pair_table_12.json'))
for k,v in T['tracks'].items(): v.setdefault('id',k)
cr=open(os.environ['CRATE_FILE']).read().split()
base='/workspace/mixes/src2/plan_mix12_r1e.json'
ctx=R.Ctx(T,cr,dry=C.selective_audio_dry,base=base)
_ok0,_soft0=ctx.ok,ctx.soft
ctx.ok=lambda T_,a,b,w,ia: C._veto_ok(T_,a,b,w,ia) and _ok0(T_,a,b,w,ia)
ctx.badwin|=C.seeded_badwin()
import blend_gate as BG
ctx.badwin|=BG.proven_bad_windows()
a,b='F1NCnCxyhqc','OYzCe1T_Gpg'
plan=json.load(open(base)); ia=R.ia_of(plan,7); print('ia',ia)
row=ctx.row(a,b,ia); print('key_ok',row.get('key_ok'),'nwins',len(row['wins']))
seen=set()
for w in row['wins']:
    t=tuple(w['w'])
    if t in seen: continue
    seen.add(t)
    ok=ctx.ok(T,a,b,w,ia); bad=(a,b,t) in ctx.badwin
    vr,_=V.classify(a,b,t)
    sf=_soft0(T,a,b,w,ia) if _soft0 else None
    print(t,'strict_ok',ok,'badwin',bad,'veto',vr,'soft',None if sf is None else round(sf,1),'pen',w['pen'],'both',w['both'],'R',w['R'],'step',w['step'],'boff',w['boff'])
print('PICK', R.pick(ctx,a,b,ia,(),40,True))

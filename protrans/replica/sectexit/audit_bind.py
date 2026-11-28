import json,os,sys,glob,collections,math
import numpy as np
sys.path.insert(0,'/workspace/mixes/protrans'); sys.path.insert(0,'/workspace/mixes/protrans/replica')
PIN='/workspace/mixes/src2_pin_n1121/st'
def sec(yt):
    for p in (f'{PIN}/{yt}.sections.json','/workspace/mixes/src2/st/%s.sections.json'%yt):
        if os.path.exists(p): return json.load(open(p))
def emin(S,X,ia=0):
    emax=(S['music_end']//16)*16; e=max(ia+96-X,ia+int((emax-ia)*0.5)); e+=(-e)%16; return min(e,emax),emax
out={}
# dev-27 base picks
d=json.load(open('../joint_work/measure_dev27_base27.json'))
import measure_bass_wait_1128 as M
a_yt={p['id']:p['a']['yt'] for p in M.DEV_PAIRS}; b_yt={p['id']:p['b']['yt'] for p in M.DEV_PAIRS}
def stats(name,items):
    n=0;c=collections.Counter();X=collections.Counter();K=collections.Counter()
    for (win,S,Sb) in items:
        if not win or S is None: continue
        kind,e,p,ib,x=win; n+=1; lo,hi=emin(S,x)
        c['e==emin']+= (kind=='n' and e==lo); c['e==e_max']+=(kind=='n' and e==hi); c['e<emin(old rule would forbid)']+=(kind=='n' and e<lo)
        c['ib==0']+=(ib==0); c['ib==80(upper bound of 0..80)']+=(ib==80); c['ib>=64']+=(ib>=64)
        c['e at outro or later']+=(e>=S['outro_start'])
        c['blend ends before first breakdown']+=bool(S.get('breakdown')) and e<=S['breakdown']+1 and (S.get('drop2') is not None)
        X[x]+=1;K[kind]+=1
    print(name,'n',n,{k:f'{v}/{n}' for k,v in c.items()},'X',dict(X),'kind',dict(K))
    out[name]=dict(n=n,**{k:v for k,v in c.items()},X=dict(X),kind=dict(K))
stats('dev27_default',[(d['picks'][i]['win'] if 'win' in d['picks'][i] else None, sec(a_yt[i]),None) for i in d['picks'] if i in a_yt and 'error' not in d['picks'][i]])
fr=[json.loads(l) for l in open('../gate_ckpt/n1126f_rgdef.jsonl')]
fa={}
for r in fr:
    f=f'/workspace/mixes/protrans/corpus_v2/features/{r["id"]}.json'
    if os.path.exists(f):
        j=json.load(open(f)); fa[r['id']]=j['track_a']['sections']
stats('fresh18_default',[(r.get('win'),fa.get(r['id']),None) for r in fr if r['id'] in fa])
# pro: what share of pro exits the old rule cannot reach
import pandas as pd
df=pd.read_json('pro_exit_rows.json'); feats={}
n=0;forb=0;forb_half=0
for p in glob.glob('/workspace/mixes/protrans/corpus_v2/features/*.json'):
    j=json.load(open(p)); 
    if j.get('error') or not j.get('pro_decision'): continue
    S=j['track_a']['sections']; ex=j['pro_decision']['outgoing_exit_bar']; ov=j.get('overlap_bars')
    if ex is None or ov is None: continue
    X=16 if ov<24 else 32; e=ex+X; lo,hi=emin(S,X); n+=1; forb+=(e<lo); 
print('pro corpus: blend end (exit start + 16/32) below old emin(ia=0):',forb,'/',n, round(forb/n,3))
out['pro_forbidden_rate_ia0']=round(forb/n,3)
json.dump(out,open('audit_bind.json','w'),indent=1,default=int)

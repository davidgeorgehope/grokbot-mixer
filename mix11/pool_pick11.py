#!/usr/bin/env python3
"""Mix 11 re-pick from plan_mix11_a.pool.json without cb2sbJ-ii-I (Memory Lane): its own breakdown (bars 128-144) is either blended over
(N1 -7 dB) or exposed (E4/drums_only), and no key-compatible partner pair avoids both. Pool plans most similar to plan_b first
(unchanged blends already passed the full render's tests); dry (meta tests + entry_cliff) then per-blend audio gate."""
import json,os,sys,copy,time
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,'/workspace/mixes/src2');os.chdir('/workspace/mixes/src2')
import plan_search as PS, blend_gate as BG
base=json.load(open('plan_mix11_a.json'));pb=json.load(open('plan_mix11_b.json'))
bw={(x['id'],y['id'],tuple(x['out_win'])) for x,y in zip(pb,pb[1:]) if x.get('out_win')}
bad={(a,b,tuple(w)) for a,b,w in [('-Lfw-kqBdwM','YFMvngI33oE',('n',128,None,32,16)),('MoYkYkoeb84','5196v8VY1LI',('n',128,None,16,16)),('hNV8hn33JUU','1WOi5IRuO7Y',('la',208,192,16,16))]}
bad|=BG.proven_bad_windows()
P=json.load(open('plan_mix11_a.pool.json'))
tmpl={p['id']:p for p in base}
def mk(d):
  out=[]
  for k,t in enumerate(d['seq']):
    s=copy.deepcopy(tmpl.get(t,{'id':t,'kw':{'pre':16,'build':True},'anchor':False}));s['id']=t;s['tech']='first' if k==0 else 'blend'
    if k<len(d['bl']):s['out_win']=list(d['bl'][k]['w'])
    else:s.pop('out_win',None)
    out.append(s)
  return out
c=[]
for d in P:
  if 'cb2sbJ-ii-I' in d['seq'] or d['fails']:continue
  ws={(w['a'],w['b'],tuple(w['w'])) for w in d['bl']}
  if ws&bad:continue
  c.append((-len(ws&bw),len(c),d))
c.sort(key=lambda x:(x[0],x[1]));print('pool candidates',len(c),'best shared',-c[0][0],flush=True)
def run(k):
  d=c[k][2];q=mk(d);r=PS.dry(q,f'pp{k%2}_{k}');bad_t=[x for x,v in (r.get('tests') or {}).items() if v is False]
  return k,q,r.get('all_ok'),r.get('len_min'),bad_t,r.get('entry_cliffs'),r.get('error')
done=0
with ThreadPoolExecutor(2) as ex:
  for k,q,ok,ln,bt,cl,er in ex.map(run,range(min(len(c),120))):
    print(k,'shared',-c[k][0],'ok',ok,'len',ln,'bad',bt,'cliffs',bool(cl),er,flush=True)
    if ok and (ln or 0)>=60 and not cl:
      f=f'plan_mix11_p{done}.json';json.dump(q,open(f,'w'),indent=1);print('WROTE',f,flush=True);done+=1
      if done>=3:break

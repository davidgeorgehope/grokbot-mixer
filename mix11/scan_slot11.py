#!/usr/bin/env python3
"""Mix 11: Memory Lane (cb2sbJ-ii-I) can neither be blended over its own breakdown (N1) nor exposed (E4/drums_only). Re-pick its slot:
drop it, or replace it with each unused crate track; build windows with repair.build (planner's own legal-window filters), dry each, keep passers >= 60 min."""
import json,os,sys,time
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,'/workspace/mixes/src2');os.chdir('/workspace/mixes/src2')
import plan_search as PS, repair as R
T=json.load(open('pair_table_10r6.json'));cr=PS.crate()
ctx=R.Ctx(T,cr,dry=PS.dry,base='plan_mix11_b.json');plan=json.load(open('plan_mix11_b.json'))
ids=[p['id'] for p in plan];M='cb2sbJ-ii-I';i=ids.index(M);unused=[c for c in cr if c not in ids]
seqs=[('drop_out',None,ids[:i]+ids[i+1:])]+[('replace_out',c,ids[:i]+[c]+ids[i+1:]) for c in unused]
ban={(ids[i-1],M),(M,ids[i+1])}
built=[]
for mv,c,seq in seqs:
  b=R.build(ctx,plan,seq,{},ban=ban,fill=False)
  if b:built.append((b[0],mv,c,b[1]))
built.sort(key=lambda x:x[0]);print('buildable',len(built),'of',len(seqs),flush=True)
def run(k):
  cost,mv,c,P=built[k];r=PS.dry(P,f'scan{k%2}_{k}');bad=[x for x,v in (r.get('tests') or {}).items() if v is False]
  return k,cost,mv,c,r.get('all_ok'),r.get('len_min'),bad,r.get('entry_cliffs'),P
found=0
with ThreadPoolExecutor(2) as ex:
  for res in ex.map(run,range(len(built))):
    k,cost,mv,c,ok,ln,bad,cl,P=res;print(k,mv,c,round(cost,1),'ok',ok,'len',ln,'bad',bad,flush=True)
    if ok and (ln or 0)>=60 and not cl:
      json.dump(P,open(f'plan_mix11_c{found}.json','w'),indent=1);print('WROTE',f'plan_mix11_c{found}.json',[p['id'] for p in P][i-1:i+2],flush=True);found+=1
      if found>=3:break

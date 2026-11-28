#!/usr/bin/env python3
"""Mix 11: dry-check plan_b with other windows for Memory Lane > Lilies (table windows that do not start on Memory Lane's breakdown)."""
import json,sys,os,copy
sys.path.insert(0,'/workspace/mixes/src2');os.chdir('/workspace/mixes/src2')
import plan_search as PS
p=json.load(open('plan_mix11_b.json'));i=next(k for k,x in enumerate(p) if x['id']=='cb2sbJ-ii-I')
cands=[['n',144,None,64,32]]
for w in cands:
  q=copy.deepcopy(p);q[i]['out_win']=w
  r=PS.dry(q,'tw');bad=[k for k,v in (r.get('tests') or {}).items() if v is False]
  print(w,'all_ok',r.get('all_ok'),'len',r.get('len_min'),'bad',bad,'cliffs',r.get('entry_cliffs'),r.get('error'),flush=True)
  if r.get('all_ok') and (r.get('len_min') or 0)>=60:
    json.dump(q,open('plan_mix11_c.json','w'),indent=1);print('WROTE plan_mix11_c.json',w);break

"""03:45 ET slot swaps on plan_mix13_rep.json (parent steer): slot 18 9HglCFlxxuY (C2, no repair candidates) -> l4XZ-wqc4vQ Surrender (only crate
track with key-ok windows both sides); closer gbD9mt0T10g (downbeats) -> 4AKSpPkZAuE Touch (V1) or N4mzOUMNsuI Midnight Sound (V2).
Windows = the pair table's best window. Each variant: plan_search.dry (>=60 min, all_ok) then the full clip audio gate. First pass wins -> plan_mix13.json."""
import json,os,sys,copy
os.chdir('/workspace/mixes/src2');sys.path.insert(0,'.')
import plan_search as PS, blend_gate as BG
T=json.load(open('pair_table_13.json'))['pairs']
def w(a,b):return T[f'{a}>{b}']['wins'][0]['w']
base=json.load(open('plan_mix13_rep.json'))
def make(closer):
  P=copy.deepcopy(base);ids=[p['id'] for p in P]
  i=ids.index('9HglCFlxxuY');P[i-1]['out_win']=w(P[i-1]['id'],'l4XZ-wqc4vQ')
  P[i]=dict(P[i],id='l4XZ-wqc4vQ',out_win=w('l4XZ-wqc4vQ',P[i+1]['id']))
  P[-2]['out_win']=w(P[-2]['id'],closer);P[-1]=dict(P[-1],id=closer,out_win=None)
  return P
for tag,closer in (('v1','4AKSpPkZAuE'),('v2','N4mzOUMNsuI')):
  P=make(closer);json.dump(P,open(f'plan_mix13_{tag}.json','w'))
  r=PS.dry(P,f'm13{tag}');print(tag,'dry all_ok',r.get('all_ok'),'len',r.get('len_min'),{k:v for k,v in (r.get('tests') or {}).items() if not v},flush=True)
  if not r.get('all_ok') or r.get('len_min',0)<60:continue
  ok,R=BG.gate_dry_plan(P,9.0,jobs=int(os.environ.get('PFW') or 1),tag=f'm13{tag}')
  bad=[(x['a'],x['b'],[f['check'] for f in x.get('blend_fails') or []]+[f['check'] for f in x.get('mix_level') or []]) for x in R.values() if not x['ok']]
  print(tag,'GATE','PASS' if ok and not bad else 'FAIL',bad,flush=True)
  if ok and not bad:
    json.dump(P,open('plan_mix13.json','w'));json.dump(dict(plan='plan_mix13.json',variant=tag,fails=[]),open('/workspace/mixes/mix13/last_gate.json','w'))
    print('WINNER',tag);sys.exit(0)
sys.exit(2)

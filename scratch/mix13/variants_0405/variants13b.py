"""03:47 ET: keep 9HglCFlxxuY, try its later-exit table windows to I9QG (C2 was the outgoing under its body at the exit-144 window); closer
gbD9mt0T10g (downbeats) -> 4AKSpPkZAuE Touch, window n144/16/32 (table best). First dry all_ok >=60 then full clip gate; pass -> plan_mix13.json."""
import json,os,sys,copy
os.chdir('/workspace/mixes/src2');sys.path.insert(0,'.')
import plan_search as PS, blend_gate as BG
base=json.load(open('plan_mix13_rep.json'))
for tag,w9 in (('v3a',['n',176,None,16,16]),('v3b',['n',160,None,32,16]),('v3c',['n',176,None,32,16]),('v3d',['n',160,None,16,32])):
  P=copy.deepcopy(base);ids=[p['id'] for p in P];i=ids.index('9HglCFlxxuY');P[i]['out_win']=w9
  P[-2]['out_win']=['n',144,None,16,32];P[-1]=dict(P[-1],id='4AKSpPkZAuE',out_win=None)
  json.dump(P,open(f'plan_mix13_{tag}.json','w'))
  r=PS.dry(P,f'm13{tag}');print(tag,'dry all_ok',r.get('all_ok'),'len',r.get('len_min'),{k:v for k,v in (r.get('tests') or {}).items() if not v},flush=True)
  if not r.get('all_ok') or r.get('len_min',0)<60:continue
  ok,R=BG.gate_dry_plan(P,9.0,jobs=int(os.environ.get('PFW') or 1),tag=f'm13{tag}')
  bad=[(x['a'],x['b'],[f['check'] for f in x.get('blend_fails') or []]+[f['check'] for f in x.get('mix_level') or []]) for x in R.values() if not x['ok']]
  print(tag,'GATE','PASS' if ok and not bad else 'FAIL',bad,flush=True)
  if ok and not bad:
    json.dump(P,open('plan_mix13.json','w'));json.dump(dict(plan='plan_mix13.json',variant=tag,fails=[]),open('/workspace/mixes/mix13/last_gate.json','w'))
    print('WINNER',tag);sys.exit(0)
sys.exit(2)

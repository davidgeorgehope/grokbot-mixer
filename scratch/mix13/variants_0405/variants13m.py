"""04:00 ET: closer swap to Midnight Sound / diagnostic. argv: tag w9|keep closer closer_win"""
import json,os,sys,copy,ast
os.chdir('/workspace/mixes/src2');sys.path.insert(0,'.')
import plan_search as PS, blend_gate as BG
tag,w9,closer,cw=sys.argv[1],sys.argv[2],sys.argv[3],ast.literal_eval(sys.argv[4])
P=copy.deepcopy(json.load(open('plan_mix13_rep.json')));ids=[p['id'] for p in P];i=ids.index('9HglCFlxxuY')
if w9!='keep':P[i]['out_win']=ast.literal_eval(w9)
P[-2]['out_win']=cw;P[-1]=dict(P[-1],id=closer,out_win=None)
json.dump(P,open(f'plan_mix13_{tag}.json','w'))
r=PS.dry(P,f'm13{tag}');print(tag,'dry all_ok',r.get('all_ok'),'len',r.get('len_min'),{k:v for k,v in (r.get('tests') or {}).items() if not v},r.get('error'),flush=True)
if not r.get('all_ok') or r.get('len_min',0)<60:sys.exit(2)
ok,R=BG.gate_dry_plan(P,9.0,jobs=int(os.environ.get('PFW') or 1),tag=f'm13{tag}')
bad=[(x['a'],x['b'],[f['check'] for f in x.get('blend_fails') or []]+[f['check'] for f in x.get('mix_level') or []]) for x in R.values() if not x['ok']]
print(tag,'GATE','PASS' if ok and not bad else 'FAIL',bad,flush=True)
if ok and not bad:print('WINNER',tag);sys.exit(0)
sys.exit(2)

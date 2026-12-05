"""04:10 ET last batch. argv: tag ember_repl pre9 (pUUrJH7jzAQ|QeOaNGKUybE). Ember (6YDKymmWe9o, fails in AND out on beat grid) -> ember_repl;
Saviour slot -> pre9; closer Touch n144/16/32 (vA passed dry with it). Changed blends get out_win=None (mix_simple picks from allowed windows)."""
import json,os,sys,copy
os.chdir('/workspace/mixes/src2');sys.path.insert(0,'.')
import plan_search as PS, blend_gate as BG
tag,er,pre=sys.argv[1:4]
P=copy.deepcopy(json.load(open('plan_mix13_rep.json')));ids=[p['id'] for p in P]
i=ids.index('6YDKymmWe9o');P[i-1]['out_win']=None;P[i]=dict(P[i],id=er,out_win=None)
j=ids.index('pUUrJH7jzAQ');P[j-1]['out_win']=None;P[j]=dict(P[j],id=pre,out_win=None);P[j+1]['out_win']=None
P[-2]['out_win']=['n',144,None,16,32];P[-1]=dict(P[-1],id='4AKSpPkZAuE',out_win=None)
json.dump(P,open(f'plan_mix13_{tag}.json','w'))
r=PS.dry(P,f'm13{tag}');print(tag,'dry all_ok',r.get('all_ok'),'len',r.get('len_min'),{k:v for k,v in (r.get('tests') or {}).items() if not v},r.get('error'),flush=True)
if not r.get('all_ok') or r.get('len_min',0)<60:sys.exit(2)
ok,R=BG.gate_dry_plan(P,9.0,jobs=1,tag=f'm13{tag}')
bad=[(x['a'],x['b'],[f['check'] for f in x.get('blend_fails') or []]+[f['check'] for f in x.get('mix_level') or []]) for x in R.values() if not x['ok']]
print(tag,'GATE','PASS' if ok and not bad else 'FAIL',bad,flush=True)
if ok and not bad:print('WINNER',tag);sys.exit(0)
sys.exit(2)

import copy,json,os,sys
os.chdir('/workspace/mixes/src2');sys.path.insert(0,'/workspace/mixes/src2')
import plan_search as PS
P0=json.load(open('plan_mix11_d3.json'))
for k,combo in enumerate(json.loads(sys.argv[1])):
  P=copy.deepcopy(P0)
  for i,w in combo.items():P[int(i)]['out_win']=w
  try:r=PS.dry(P,f'dc{k}')
  except Exception as e:print(combo,'ERR',str(e)[:300],flush=True);continue
  fails=[x for x,ok in (r.get('tests') or {}).items() if not ok]
  print(combo,'all_ok',r.get('all_ok'),'len',r.get('len_min'),'fails',fails,flush=True)
  if r.get('all_ok') and r.get('len_min',0)>=60:json.dump(P,open(f'plan_mix11_d4_c{k}.json','w'),indent=1)

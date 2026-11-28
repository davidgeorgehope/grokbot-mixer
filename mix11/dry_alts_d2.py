import copy,json,os,sys
os.chdir('/workspace/mixes/src2');sys.path.insert(0,'/workspace/mixes/src2')
import plan_search as PS
P0=json.load(open('plan_mix11_d2.json'));out=[]
for k,w in enumerate(json.loads(sys.argv[1])):
  P=copy.deepcopy(P0);P[23]['out_win']=w
  try:r=PS.dry(P,f'da{k}')
  except Exception as e:print(w,'ERR',str(e)[:200]);continue
  fails=[x for x,ok in (r.get('tests') or {}).items() if not ok]
  print(w,'all_ok',r.get('all_ok'),'len',r.get('len_min'),'fails',fails,'vocal',r.get('vocal_clash'),flush=True)
  if r.get('all_ok') and r.get('len_min',0)>=60:json.dump(P,open(f'plan_mix11_d3_cand{k}.json','w'),indent=1)

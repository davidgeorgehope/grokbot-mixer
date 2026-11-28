import copy,json,os,sys
os.chdir('/workspace/mixes/src2');sys.path.insert(0,'/workspace/mixes/src2')
import repair as R
P0=json.load(open('plan_mix11_d4.json'))
for k,spec in enumerate(json.loads(sys.argv[1])):
  P=copy.deepcopy(P0)
  for i,w in spec.get('set',{}).items():P[int(i)]['out_win']=w
  for t in spec.get('drop',[]):P=[x for x in P if x['id']!=t]
  for t,w in spec.get('win',{}).items():
    for x in P:
      if x['id']==t:x['out_win']=w
  try:r=R.audio_dry(P,f'cb{k}')
  except Exception as e:print(spec,'ERR',str(e)[:300],flush=True);continue
  fails=[x for x,ok in (r.get('tests') or {}).items() if not ok]
  print(spec,'all_ok',r.get('all_ok'),'len',r.get('len_min'),'fails',fails,'audio',r.get('audio_culprits'),flush=True)
  if r.get('all_ok'):json.dump(P,open(f'plan_mix11_d6_c{k}.json','w'),indent=1)

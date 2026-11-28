import copy,json,os,sys
os.chdir('/workspace/mixes/src2');sys.path[:0]=['/workspace/mixes/src2','/workspace/mixes/src/tests','/workspace/mixes/src/build_qa']
import blend_gate as BG,sections as S
import checks as C
P0=json.load(open('plan_mix11_d3.json'))
for k,combo in enumerate(json.loads(sys.argv[1])):
  P=copy.deepcopy(P0)
  for i,w in combo.items():P[int(i)]['out_win']=w
  f=f'_bg_sc{k}_plan.json';json.dump(P,open(f,'w'));M=BG.dry_meta(f,f'sc{k}');os.remove(f)
  T=M['trans'];out=[];drop=[]
  for i,t in enumerate(T):
    A,B=M['decks'][i],M['decks'][i+1];X=int(t['end_bar']-t['start_bar']);sa,sb=S.get(t['a'],'/workspace/mixes/src2'),S.get(t['b'],'/workspace/mixes/src2')
    out.append(A['full_map'][-1][0]+1>=sa['outro_start']);fb=[s for s,_ in B['full_map']];drop.append(X<len(fb) and abs(fb[X]-sb['drop1'])<=8)
  print(combo,'n',len(T),'out',sum(out),'need',0.7*len(T),'drop',sum(drop),'need',len(T)/3,'out_fail_idx',[i for i,x in enumerate(out) if not x],flush=True)

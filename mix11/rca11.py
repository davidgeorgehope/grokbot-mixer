import json,os,sys,subprocess,copy
sys.path.insert(0,'/workspace/mixes/src2');os.chdir('/workspace/mixes/src2')
import plan_search as PS, repair as R
T=json.load(open('pair_table_10r6.json'));cr=PS.crate()
ctx=R.Ctx(T,cr,dry=PS.dry,base='plan_mix11_b.json');plan=json.load(open('plan_mix11_b.json'))
ids=[p['id'] for p in plan];M='cb2sbJ-ii-I';i=ids.index(M);unused=[c for c in cr if c not in ids]
def show(name,P):
  json.dump(P,open('_rca.json','w'));subprocess.run([sys.executable,'mix_simple.py','--plan','_rca.json','--out','_rca','--dry'],capture_output=True)
  Mt=json.load(open('_rca_dry_meta.json'));B=Mt['bar_sec'];r=PS.predict('_rca_dry')
  print('==',name,'len',round(Mt['len_sec']/60,2),'E4',r['E4'],'drum_runs',r['drum_runs'],'tests',{k:v for k,v in r['tests'].items() if v is False})
  for t in Mt['trans'][max(0,i-2):i+3]: print('  trans',round(t['start_bar']*B/60,2),'-',round(t['end_bar']*B/60,2),t['a'],'>',t['b'])
  for e in r['E4']:
    mm,nb=e;m,s=map(int,mm.split(':'));sec=m*60+s
    print('  E4 at',mm,'decks:',[(d['id'],round(d['start_bar']*B/60,1),round(d['end_bar']*B/60,1)) for d in Mt['decks'] if d['start_bar']*B<=sec<=d['end_bar']*B])
  for k in ('_rca.json','_rca_dry_meta.json'):
    try:os.remove(k)
    except: pass
show('plan_b (Memory Lane, e=160 window)',plan)
for c in ('QEg05k1BNaw','yogt46dJJ4g'):
  b=R.build(ctx,plan,ids[:i]+[c]+ids[i+1:],{},ban={(ids[i-1],M),(M,ids[i+1])})
  if b:print(c,[ (p['id'],p.get('out_win')) for p in b[1][i-1:i+3]]);show('replace_out '+c,b[1])

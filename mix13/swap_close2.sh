#!/usr/bin/env bash
# usage: swap_close2.sh TAG Y1,Y2  - closing slots of the 59.79 r59b plan become n1dO > LJJ4 (Stars Align) > Y (replaces JUns, the -36.8 LUFS E4-lull track, and jIqX).
# Window combos tried latest-LJJ4-exit first (coverage + length); first dry all_ok >=59 -> real-audio gateX -> chain (once).
set -uo pipefail
TAG=$1 YS=$2; R=/workspace/mixes; M=$R/mix13; J=$R/jobs; cd $R/src2; . $M/env13.sh
export CRATE_FILE=$M/crate_ok.txt SEESAW_BANFILE=$M/window_ban.json OMP_NUM_THREADS=1
python3 -u - $TAG $YS <<'P' || exit 1
import json,sys,os;sys.path.insert(0,'.')
import plan_search as PS, blend_gate as BG
tag,ys=sys.argv[1],sys.argv[2].split(',')
T=json.load(open('pair_table_13.json'));P0=json.load(open('plan_mix13_r59b_cur.json'))
bad=BG.proven_bad_windows();base={p['id']:p for p in json.load(open('plan_mix13_base.json'))}
def W(a,b):return [x for x in T['pairs'][f'{a}>{b}']['wins'] if (a,b,tuple(x['w'])) not in bad]
i=[p['id'] for p in P0].index('JUnsLBoOp_Q');A=sorted([x for x in W('n1dOiesZS1g','LJJ4cJzpjKk') if x['w'][1]<int(os.environ.get('ABAR','999'))],key=lambda x:x['pen'])[:int(os.environ.get('NA','4'))]
combos=[]
for y in ys:
  for b in W('LJJ4cJzpjKk',y):
    for a in A: combos.append((-b['w'][1],a['pen']+b['pen'],y,a['w'],b['w']))
combos.sort(key=lambda c:(c[0],c[1]));print(tag,'combos',len(combos),flush=True);n=0
for _,pen,y,wa,wb in combos:
  P=[dict(p) for p in P0[:i]];P[i-1]['out_win']=wa
  x=dict(base.get('LJJ4cJzpjKk',{'id':'LJJ4cJzpjKk','kw':{'pre':16,'build':True}}));x['tech']='blend';x['out_win']=wb;P.append(x)
  z=dict(base.get(y,{'id':y,'kw':{'pre':16,'build':True}}));z['tech']='blend';z.pop('out_win',None);P.append(z)
  r=PS.dry(P,f'{tag}{n}');n+=1;fl=[k for k,v in (r.get('tests') or {}).items() if not v]
  if r.get('error'):continue
  print(y,wa,wb,'len',r.get('len_min'),'all_ok',r.get('all_ok'),fl,flush=True)
  if r.get('all_ok') and (r.get('len_min') or 0)>=59:
    json.dump(P,open(f'plan_mix13_{tag}.json','w'),indent=1);print('CHOSEN',y,wa,wb,flush=True);sys.exit(0)
  if n>=40:break
sys.exit('no combo passes dry at >=59')
P
[ -f $M/.gate_pass ] && { echo "another job already launched"; exit 0; }
PFW=$(workers) python3 $M/gateX.py $R/src2/plan_mix13_$TAG.json $M/gate_$TAG.json g13$TAG || exit 2
echo "{\"plan\":\"src2/plan_mix13_$TAG.json\",\"min_len\":59,\"gate\":\"pass\",\"at\":\"$(date -Is)\"}" > $M/ready_$TAG.json
[ -f $M/.gate_pass ] && { echo "another job already launched"; exit 0; }
cp plan_mix13_$TAG.json plan_mix13.json; touch $M/.gate_pass; cd $R && bash $J/mix13_chain.sh launch

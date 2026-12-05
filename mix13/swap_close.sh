#!/usr/bin/env bash
# Mix 13 (08:08 ET): replace JUnsLBoOp_Q (Logistics - Signs, -36.8 LUFS, quietest crate track: every window change on n1dO>JUns opened a 32-bar E4 lull)
# with LJJ4cJzpjKk (1991 & Grace Barton - Stars Align, -18.0) in the 59.79-min r59b plan. Dry window combos by table pen; first all_ok >=59 -> real-audio gateX -> chain.
set -uo pipefail
R=/workspace/mixes; M=$R/mix13; J=$R/jobs; cd $R/src2; . $M/env13.sh
export CRATE_FILE=$M/crate_repair.txt SEESAW_BANFILE=$M/window_ban.json OMP_NUM_THREADS=1
python3 -u - <<'P' || exit 1
import json,sys,os;sys.path.insert(0,'.')
import plan_search as PS, blend_gate as BG
T=json.load(open('pair_table_13.json'));P0=json.load(open('plan_mix13_r59b_cur.json'))
WB=json.load(open(os.environ['SEESAW_BANFILE']));bad=BG.proven_bad_windows()
def ok(a,b,w): return (a,b,tuple(w)) not in bad and list(w) not in [list(x) for x in WB.get(f'{a}>{b}',[])]
A=[x for x in sorted(T['pairs']['n1dOiesZS1g>LJJ4cJzpjKk']['wins'],key=lambda x:x['pen']) if ok('n1dOiesZS1g','LJJ4cJzpjKk',x['w'])][:6]
B=[x for x in sorted(T['pairs']['LJJ4cJzpjKk>jIqXQ8EbKNY']['wins'],key=lambda x:x['pen']) if ok('LJJ4cJzpjKk','jIqXQ8EbKNY',x['w'])][:4]
base={p['id']:p for p in json.load(open('plan_mix13_base.json'))}
combos=sorted([(a['pen']+b['pen'],a['w'],b['w']) for a in A for b in B])
i=[p['id'] for p in P0].index('JUnsLBoOp_Q');print('combos',len(combos),'slot',i,flush=True)
for n,(pen,wa,wb) in enumerate(combos[:16]):
  P=[dict(p) for p in P0];P[i-1]['out_win']=wa
  x=dict(base.get('LJJ4cJzpjKk',{'id':'LJJ4cJzpjKk','kw':{'pre':16,'build':True}}));x['tech']='blend';x['out_win']=wb;P[i]=x
  r=PS.dry(P,f'swc{n}');fl=[k for k,v in (r.get('tests') or {}).items() if not v]
  print(n,'pen',round(pen,1),wa,wb,'len',r.get('len_min'),'all_ok',r.get('all_ok'),fl,'E4',r.get('E4'),r.get('error') or '',flush=True)
  if r.get('all_ok') and (r.get('len_min') or 0)>=59:
    json.dump(P,open('plan_mix13_swc.json','w'),indent=1);print('CHOSEN',n,flush=True);sys.exit(0)
sys.exit('no combo passes dry at >=59')
P
PFW=$(workers) python3 $M/gateX.py $R/src2/plan_mix13_swc.json $M/gate_swc.json g13swc || exit 2
echo "{\"plan\":\"src2/plan_mix13_swc.json\",\"min_len\":59,\"gate\":\"pass\",\"at\":\"$(date -Is)\"}" > $M/ready_swc.json
[ -f $M/.gate_pass ] && { echo "already launched"; exit 0; }
cp plan_mix13_swc.json plan_mix13.json; touch $M/.gate_pass; cd $R && bash $J/mix13_chain.sh launch

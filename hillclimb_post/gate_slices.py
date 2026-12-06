import json,copy,os,sys,time
import joint_plan as JPL
JPL._setup()
import blend_gate as BG
D=sys.argv[1]; plan=json.load(open(D+'/plan_tt0.json')); tag=sys.argv[2]; idx=[int(x) for x in sys.argv[3].split(',')]
for i in idx:
    a=copy.deepcopy(plan[i]);b=copy.deepcopy(plan[i+1]);a['tech']='first';b['tech']='blend';b.pop('out_win',None);b.pop('inject',None)
    f=f'{D}/_s{tag}{i}.json';json.dump([a,b],open(f,'w'))
    try:
        M=BG.dry_meta(f,'hc2'+tag);r=BG.gate_blend(M,0,9.0,os.environ.get('NUDGE'));print(tag,'blend',i,a.get('out_win'),'ok',r['ok'],sorted({x['check'] for x in r.get('blend_fails') or []}),flush=True)
    finally: os.remove(f)

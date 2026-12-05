import sys,os,json
os.chdir('/workspace/mixes/src2'); sys.path.insert(0,'/workspace/mixes/src2')
import blend_gate as BG
P=json.load(open('/workspace/mixes/scratch/mix13/ss/pool0.json'))
ok,R=BG.gate_dry_plan(P,9.0,jobs=int(os.environ.get('PFW',1)),tag='m13p0')
out={}
for i,r in sorted(R.items()):
    bf=[f['check'] for f in r.get('blend_fails') or []]; ml=[f['check'] for f in r.get('mix_level') or []]
    print(i,r['a'],'>',r['b'],'PASS' if r['ok'] else 'FAIL',bf,ml,flush=True); out[i]=dict(a=r['a'],b=r['b'],ok=r['ok'],fails=bf+ml)
json.dump(out,open('/workspace/mixes/scratch/mix13/ss/gate_pool0.json','w'),indent=1)
print('ALL PASS' if ok else 'SOME FAIL')

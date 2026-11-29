#!/bin/bash
set -euo pipefail
cd /workspace/mixes
# leave ~headroom: 2 demucs threads, one track at a time
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
python3 protrans/voc_overlap/fill_voc.py --also-pin
# leave a coverage stamp
python3 - <<'PY'
import json,os,numpy as np
MIX='/workspace/mixes'
ST=os.path.join(MIX,'src2/st')
PIN=os.path.join(MIX,'protrans/replica/st_pin_n1121/st')
dev=json.load(open(os.path.join(MIX,'protrans/replica/joint_work/measure_dev27_base27.json')))
dids=list(dev['picks'])
fresh=[json.loads(l)['id'] for l in open(os.path.join(MIX,'protrans/replica/gate_ckpt/n1127f_joint_r1fix.jsonl'))]
FEAT=os.path.join(MIX,'protrans/corpus_v2/features')
def ok(p):
    if not os.path.exists(p): return False
    v=(json.load(open(p)).get('bar') or {}).get('voc')
    return bool(v) and float(np.ptp(np.array(v,float)))>0
rows=[]
for i in dids+fresh:
    f=json.load(open(f'{FEAT}/{i}.json'))
    a,b=f['track_a']['yt'],f['track_b']['yt']
    rows.append(dict(id=i,a=a,b=b,live=ok(f'{ST}/{a}.json') and ok(f'{ST}/{b}.json'),
                     pin=ok(f'{PIN}/{a}.json') and ok(f'{PIN}/{b}.json')))
out=dict(n=len(rows), live_both=sum(r['live'] for r in rows), pin_both=sum(r['pin'] for r in rows), rows=rows)
json.dump(out, open(os.path.join(MIX,'protrans/results/voc_overlap_fill_coverage.json'),'w'), indent=1)
print('coverage live', out['live_both'], 'pin', out['pin_both'], 'of', out['n'])
PY

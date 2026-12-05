"""Every admitted pro blend, recreated with the live rules: does the lock apply, and would already_beat_aligned veto it?"""
import json,os,sys
sys.path.insert(0,'/workspace/mixes/protrans/rca_beats');sys.path.insert(0,'/workspace/mixes/protrans');sys.path.insert(0,'/workspace/mixes/src2')
import measure,cleanup,finephase as F
out='/workspace/mixes/scratch/n1rca/pro_scan.jsonl'
done={json.loads(l)['pick'] for l in open(out)} if os.path.exists(out) else set()
for pid in open('/workspace/mixes/scratch/n1rca/pro_ids.txt').read().split():
  if pid in done:continue
  try:
    o=measure.run(pid,{},tag='n1scan');l=o['lock'] or {}
    row=dict(pick=pid,lock_ms=o['lock_ms'],applied=l.get('applied'),lag=l.get('lag_ms'),true_offset=l.get('true_offset_ms'),agree=l.get('true_agree'),n=l.get('true_n'),veto=F.already_beat_aligned(l) if l else None,why=l.get('why'))
    cleanup.drop_our_src2(o.get('created') or [])
  except Exception as e:row=dict(pick=pid,error=f'{type(e).__name__}: {str(e)[-200:]}')
  open(out,'a').write(json.dumps(row)+'\n')

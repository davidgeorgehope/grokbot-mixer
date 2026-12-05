import json,os,sys
sys.path.insert(0,'/workspace/mixes/protrans/rca_beats');sys.path.insert(0,'/workspace/mixes/protrans')
import measure,cleanup
for pid in sys.argv[1:]:
  o=measure.run(pid,{},tag='n1pro')
  l=o['lock'] or {}
  print(json.dumps(dict(pick=pid,lock_ms=o['lock_ms'],applied=l.get('applied'),lag=l.get('lag_ms'),true_offset=l.get('true_offset_ms'),agree=l.get('true_agree'),n=l.get('true_n'),why=l.get('why'))),flush=True)
  cleanup.drop_our_src2(o.get('created') or [])

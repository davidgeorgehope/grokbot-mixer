import json, os, sys, time, numpy as np
ROOT='/workspace/mixes'; sys.path.insert(0, ROOT+'/protrans')
import paths, recreate, cleanup
import run_admitted_tune as T
pid='joe_syntax_hospital__09'
rec={r['id']:r for r in T.load_recs()}[pid]
rules=json.load(open(paths.RULES))
sa=os.path.join(paths.LIB,rec['a']['yt']+'.m4a'); sb=os.path.join(paths.LIB,rec['b']['yt']+'.m4a')
info=recreate.recreate(rec['a']['yt'],rec['b']['yt'],sa,sb,hint_a_played_sec=rec['window'].get('hint_a_played_sec'),rules=rules,tag='rca1128')
print('win',info['win'],info['fam'],flush=True)
sys.path.insert(0,paths.SRC2); os.chdir(paths.SRC2)
import blend_diag, engine
M=json.load(open(info['meta_path']))
s0,A,B=blend_diag.crop_decks(M,0)
t=M['trans'][0]
np.savez_compressed(ROOT+'/scratch/rca1128/decks.npz',A=A.astype(np.float16),B=B.astype(np.float16),s0=s0,BS=engine.BS,BEAT=engine.BEAT,BAR=engine.BAR,start=t['start_bar'],end=t['end_bar'])
json.dump({k:t.get(k) for k in t if k not in('a_map',)},open(ROOT+'/scratch/rca1128/trans_meta.json','w'),default=str,indent=1)
json.dump({'decks':[{k:(v if not isinstance(v,(list,dict)) or k in('auto',) else None) for k,v in d.items() if k!='full_map'} for d in M['decks'][:2]]},open(ROOT+'/scratch/rca1128/deck_meta.json','w'),default=str)
print('ours',info['ours'],flush=True)
os.system(f"cp {info['ours']} {ROOT}/scratch/rca1128/ours_clip.mp3")
cleanup.drop_our_src2(info.get('created') or [])
print('done')

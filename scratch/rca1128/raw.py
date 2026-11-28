import json, os, sys, copy, numpy as np
ROOT='/workspace/mixes'; sys.path.insert(0, ROOT+'/protrans'); sys.path.insert(0, ROOT+'/protrans/replica')
import paths, recreate, cleanup, run_admitted_tune as T
pid='joe_syntax_hospital__09'
rec={r['id']:r for r in T.load_recs()}[pid]
sa=os.path.join(paths.LIB,rec['a']['yt']+'.m4a'); sb=os.path.join(paths.LIB,rec['b']['yt']+'.m4a')
info=recreate.recreate(rec['a']['yt'],rec['b']['yt'],sa,sb,hint_a_played_sec=rec['window'].get('hint_a_played_sec'),rules=json.load(open(paths.RULES)),tag='rca1128r')
sys.path.insert(0,paths.SRC2); os.chdir(paths.SRC2)
import blend_diag as BD
M=json.load(open(info['meta_path'])); M2=copy.deepcopy(M)
for d in M2['decks'][:2]:
    d['auto']=dict(gain=[[-1e6,1.0],[1e6,1.0]]); d.pop('dswap',None); d.pop('graphcut',None)
s0,A,B=BD.crop_decks(M2,0)
np.savez_compressed(ROOT+'/scratch/rca1128/raw_decks.npz',A=A.astype(np.float16),B=B.astype(np.float16),s0=s0)
cleanup.drop_our_src2(info.get('created') or [])
print('ok')

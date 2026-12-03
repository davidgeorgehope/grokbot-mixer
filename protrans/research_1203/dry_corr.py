import json,sys,os
sys.path[:0]=['/workspace/mixes/protrans/replica','/workspace/mixes/protrans','/workspace/mixes/src2']
import numpy as np
import measure_sx_1128 as SX
M=SX.M
import bass_entry_shift as BES
sys.path.insert(0,'/workspace/mixes/protrans/replica')
import lows_hole as LH
OUT='/workspace/mixes/protrans/research_1202/drum_density/eval_highs_ovl'
def pred(a,b,win,mode='raw'):
    e,ib,X=int(win[1]),int(win[3]),int(win[4])
    la,lb=BES._lows(a),BES._lows(b)
    pre=2;post=2
    n=X+pre+post
    A=np.full(n,-80.0);B=np.full(n,-80.0)
    for j in range(n):
        k=j-pre
        if k<X and 0<=e-X+k<len(la): A[j]=la[e-X+k]
        if k>=0 and 0<=ib+k<len(lb): B[j]=lb[ib+k]
        if k>=X and 0<=ib+k<len(lb): B[j]=lb[ib+k]
    if mode=='raw':
        s=10*np.log10(10**(A/10)+10**(B/10)+1e-12)
    return LH.lows_hole(s,pre,pre+X), s
if __name__=='__main__':
    ids={p['id']:p for p in M.DEV_PAIRS}
    xs=[];ys=[]
    for eng in 'dj':
        d=json.load(open(f'{OUT}/measure_dev27_{eng}_base.json'))
        for r in d['rows']:
            p=ids[r['id']]; w=r['win']
            v,_=pred(p['a']['yt'],p['b']['yt'],w)
            xs.append(v);ys.append(r['lows_hole'])
            print(eng,r['id'],w,round(v,1),r['lows_hole'],r['lows_hole_flag'])
    from scipy.stats import spearmanr
    print(spearmanr(xs,ys))

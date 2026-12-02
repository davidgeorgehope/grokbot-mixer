import json,sys,numpy as np,glob,os
sys.path.insert(0,'/workspace/mixes/src2'); sys.path.insert(0,'/workspace/mixes/protrans')
import band_eq as BE
rows=json.load(open('/workspace/mixes/protrans/replica/band_eq/band_eq_pro.json'))['rows']
FE='/workspace/mixes/protrans/corpus_v2/features/'
def metrics(dl,st,en,rel=True):
    n=int(dl.get('n_bars') or len(dl['all']['a']))
    R={}
    for nm in ('all','bass','mids','highs'):
        if rel: R[nm]=(BE._rel(dl[nm]['a'][:n])[0],BE._rel(dl[nm]['b'][:n])[0])
        else: R[nm]=(np.array(dl[nm]['a'][:n],float),np.array(dl[nm]['b'][:n],float))
    sl=slice(st,en); m={}
    for nm in ('all','mids','highs'):
        a,b=R[nm]; m[nm+'_both_full']=int(np.sum((a[sl]>-6)&(b[sl]>-6)))
    # full kit: mids and highs and fader all full on both decks
    fa=(R['mids'][0][sl]>-6)&(R['highs'][0][sl]>-6)&(R['all'][0][sl]>-6); fb=(R['mids'][1][sl]>-6)&(R['highs'][1][sl]>-6)&(R['all'][1][sl]>-6)
    m['kit_both_full']=int(np.sum(fa&fb))
    # outgoing EQ residual while incoming is arriving (b all>-12) and outgoing still up (a all>-12)
    cond=(R['all'][1][sl]>-12)&(R['all'][0][sl]>-12)
    for nm in ('mids','highs'):
        eq=(R[nm][0]-R['all'][0])[sl]
        m[nm+'_out_eq_overlap']=float(np.median(eq[cond])) if cond.sum()>=2 else None
        eqb=(R[nm][1]-R['all'][1])[sl]
        m[nm+'_in_eq_overlap']=float(np.median(eqb[cond])) if cond.sum()>=2 else None
    # when (fraction of overlap) outgoing mids/highs first drop below -6 rel
    for nm in ('mids','highs','all'):
        a=R[nm][0][st:en]; i=BE._first(a<-6,1)
        m[nm+'_out_cut_frac']=None if i is None else i/max(1,en-st)
    m['n_cond']=int(cond.sum()); m['L']=en-st
    return m
if __name__=='__main__':
    out=[]
    for r in rows:
        if not r.get('ok'): continue
        try: f=json.load(open(FE+r['id']+'.json'))
        except Exception: continue
        dl=f.get('deck_levels'); 
        if not dl: continue
        m=metrics(dl,r['blend_start'],r['blend_end'])
        pd=f.get('pro_decision') or {}
        m.update(id=r['id'],dj=r['dj'],truncated=r['truncated'],osec=pd.get('outgoing_section'),isec=pd.get('incoming_section'),irel=pd.get('incoming_rel_drop1'),isec_into=pd.get('incoming_bars_into_section'),osec_into=pd.get('outgoing_bars_into_section'))
        out.append(m)
    json.dump(out,open('pro_metrics.json','w')); print(len(out))

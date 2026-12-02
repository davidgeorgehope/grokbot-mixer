import json,numpy as np,sys
def db(x): return 20*np.log10(np.maximum(x,1e-4))
def lane(d,k,bars):
    pts=d['auto'].get(k)
    if not pts: return np.ones(len(bars))
    xs=np.array([p[0] for p in pts]); ys=np.array([p[1] for p in pts])
    return np.interp(bars,xs,ys)
def stats(meta):
    out=[]; D={}
    for d in meta['decks']: D.setdefault(d['id'],[]).append(d)
    decks=meta['decks']
    for i,t in enumerate(meta['trans']):
        A,B=None,None
        for d in decks:
            if d['id']==t['a'] and d['start_bar']<=t['start_bar']<d['end_bar']+1: A=d
            if d['id']==t['b'] and abs(d['start_bar']-t['start_bar'])<2: B=d
        s,e=int(t['start_bar']),int(t['end_bar']); bars=np.arange(s,e)+0.5
        g={}
        for nm,dk in (('A',A),('B',B)):
            gain=db(lane(dk,'gain',bars)); 
            g[nm]={'all':gain,'bass':gain+db(lane(dk,'low',bars)),'mids':gain+db(lane(dk,'mid',bars)),'highs':gain+db(lane(dk,'high',bars))}
        r=dict(i=i,a=t['a'],b=t['b'],L=e-s)
        for nm in ('all','mids','highs','bass'): r[nm+'_both_full']=int(np.sum((g['A'][nm]>-6)&(g['B'][nm]>-6)))
        r['kit_both_full']=int(np.sum(np.all([g['A'][n]>-6 for n in ('all','mids','highs')],axis=0)&np.all([g['B'][n]>-6 for n in ('all','mids','highs')],axis=0)))
        cond=(g['A']['all']>-12)&(g['B']['all']>-12)
        for n in ('mids','highs'):
            r[n+'_out_eq_overlap']=float(np.median((g['A'][n]-g['A']['all'])[cond])) if cond.sum() else None
            r[n+'_out_gain_overlap']=float(np.median(g['A'][n][cond])) if cond.sum() else None
        for n in ('mids','highs','all'):
            idx=np.where(g['A'][n]<-6)[0]; r[n+'_out_cut_frac']=float(idx[0]/(e-s)) if len(idx) else 1.0
        r['out_highs_max_db']=float(g['A']['highs'].max()); out.append(r)
    return out
if __name__=='__main__':
    for nm,p in (('mix12','/workspace/mixes/src2/mix12_meta.json'),('mix11','/workspace/mixes/deliver/11/mix11_d_meta.json')):
        m=json.load(open(p)); S=stats(m); json.dump(S,open(f'lane_{nm}.json','w'))
        print(nm,len(S)); 
        for k in ('L','mids_both_full','highs_both_full','kit_both_full','mids_out_eq_overlap','highs_out_eq_overlap','highs_out_gain_overlap','mids_out_cut_frac','highs_out_cut_frac','all_out_cut_frac'):
            x=np.array([r[k] for r in S if r[k] is not None],float); print(f'  {k:24s}',np.round(np.percentile(x,[0,25,50,75,100]),2))

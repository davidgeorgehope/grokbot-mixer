import json,sys,numpy as np
sys.path.insert(0,'/workspace/mixes/hillclimb')
import band_eq_frozen as BE
STEP_BARS=1/16; BEQ_MAX=10**(6/20)
def phrase_head(x):
    if x is None: return False
    r=x%8; return r<=0.26 or (8-r)<=2.5
def measures(params,X,W=(0.5,0.35,0.15)):
    p={f'{b}.{s}.{f}':float(v) for (b,s,f),v in zip(BE.PARAMS,params)}
    L=BE.build_lanes(p,0.0,float(X),float(X)/2.0)
    bars=np.arange(0,X+1e-9,STEP_BARS); out={}
    sm=0;ur=0;rg=0;bass_pt=0
    for side,uni in (('out',0),('inn',1)):
        for lane in ('low','mid','high'):
            pts=L[side][lane];lv=np.interp(bars,[q[0] for q in pts],[q[1] for q in pts])
            rg=max(rg,max(0,-lv.min()),max(0,lv.max()-BEQ_MAX))
            sm=max(sm,np.abs(np.diff(lv)).max())
            ur=max(ur,abs(lv[0]-1) if side=='out' else abs(lv[-1]-1))
            if lane=='low':
                v=np.array([q[1] for q in pts]);bass_pt=max(bass_pt,np.abs(np.diff(v)).max())
    out['knob_step']=sm;out['unity']=ur;out['range']=rg;out['bass_pt']=bass_pt
    fs=0;mono=0
    for side in ('out','inn'):
        g=np.array([q[1] for q in L[side]['gain']]);gv=np.interp(bars,[q[0] for q in L[side]['gain']],g)
        db=np.maximum(20*np.log10(np.maximum(gv,1e-6)),-24.0);dg=np.diff(gv)
        mono=max(mono,(dg.max() if side=='out' else (-dg).max()))
        for i in range(max(0,len(db)-4)):
            d=db[i+4]-db[i]
            if d<-3-1e-9 and not phrase_head(bars[i]) : fs=max(fs,-d-3)
    out['fader_step']=fs;out['fader_mono']=max(mono,0)
    # tail: outgoing deck mean-power gain per bar (fixed band weights)
    w=np.array(W)/sum(W);tb=np.arange(0,int(X))+0.5
    gs=[]
    for bnd,lane in zip(range(3),('low','mid','high')):
        pts=L['out'][lane];gs.append(np.interp(tb,[q[0] for q in pts],[q[1] for q in pts]))
    fa=np.interp(tb,[q[0] for q in L['out']['gain']],[q[1] for q in L['out']['gain']])
    pw=sum(w[b]*(fa*gs[b])**2 for b in range(3));G=10*np.log10(pw+1e-12)
    gi=np.interp(tb,[q[0] for q in L['inn']['gain']],[q[1] for q in L['inn']['gain']])
    ti=0
    for k in range(1,len(G)):
        d=G[k]-G[k-1]
        if G[k-1]>-20 and d<-6:
            if phrase_head(k) : continue
            ti=max(ti,-d-6)
    out['tail']=ti
    return out
if __name__=='__main__':
    bd=json.load(open('/workspace/mixes/hillclimb/data/band_rows.json'));sp=json.load(open('/workspace/mixes/hillclimb/split.json'))['assign']
    V=np.array([[np.nan if v is None else v for v in r['v']] for r in bd['rows']],float)
    tr=np.array([sp[r['mix']]=='train' for r in bd['rows']]);med=np.nanmedian(V[tr],0)
    R=[]
    for i,r in enumerate(bd['rows']):
        if not tr[i]: continue
        v=np.where(np.isnan(V[i]),med,V[i]);
        try:R.append(measures(v,r['blend_bars']))
        except Exception as e:R.append(None);print('err',i,e)
    ok=[r for r in R if r];print(len(ok))
    thr=dict(knob_step=.25,unity=1e-3,range=1e-6,bass_pt=.25,fader_step=1e-9,fader_mono=1e-6,tail=1e-9)
    for k,t in thr.items():
        a=np.array([r[k] for r in ok]);print(k,'pass',round(float(np.mean(a<=t)),3),'q50/90/95/99',np.round(np.percentile(a,[50,90,95,99]),3))

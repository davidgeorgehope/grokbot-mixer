import json,numpy as np,sys
sys.path.insert(0,'/workspace/mixes/mc');import feat
R='/workspace/mixes/protrans/corpus_v2/work/mixes/'
CTX={'A':(R+'p5JM5r2J8r0.m4a',1987,2031),'B':(R+'EuPkz0GFI4g.m4a',289,293),'C':(R+'yt4VIZ4VbNE.m4a',1149,1189),'D':(R+'-IwD0v7_FuQ.m4a',4071,4072),'G':(R+'7rjxiZNYVUk.m4a',2260,2261),'F':('/workspace/mixes/mc/ctx/PZ6aQYEIqm0.m4a',4298,4360)}
out={}
for k,(p,e0,e1) in CTX.items():
    t0=e0-120;t1=e1+120;y=feat.load(p,t0,t1);ps=feat.per_second(y);sy=feat.syllabic(y)
    L=np.array([d['L'] for d in ps]);vr=np.array([d['vr'] for d in ps]);low=np.array([d['low'] for d in ps])
    i0,i1=int(e0-max(0,t0)),int(e1-max(0,t0));ctx=np.r_[np.arange(0,i0-5),np.arange(i1+5,len(L))]
    ins=np.arange(i0,min(i1,len(L)));
    s_in=sy[np.clip(ins,0,len(sy)-1)];s_ctx=sy[np.clip(ctx,0,len(sy)-1)]
    print(k,'level in/out %.1f/%.1f'%(L[ins].mean(),L[ctx].mean()),'low in/out %.1f/%.1f'%(low[ins].mean(),low[ctx].mean()),'voice-ratio in/out %.3f/%.3f'%(vr[ins].mean(),vr[ctx].mean()),'syll in/out %.3f/%.3f'%(s_in.mean(),s_ctx.mean()),flush=True)

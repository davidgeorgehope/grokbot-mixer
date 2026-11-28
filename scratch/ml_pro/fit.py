import sys, json, os, numpy as np
sys.path.insert(0,'/workspace/mixes/protrans')
import score, version_match as VM, diagnose_gap as D
CC=VM.CC; SR=score.SR
def ransac_line(h, a0=1.0, tol=1.5, ar=(0.93,1.07)):
    best=None
    x=h[:,1]; y=h[:,0]
    rng=np.random.default_rng(0)
    for _ in range(4000):
        i,j=rng.choice(len(h),2,replace=False)
        if abs(x[i]-x[j])<10: continue
        a=(y[i]-y[j])/(x[i]-x[j])
        if not(ar[0]<a<ar[1]): continue
        b=y[i]-a*x[i]
        inl=np.abs(y-(a*x+b))<tol
        s=inl.sum()
        if best is None or s>best[0]: best=(s,a,b,inl)
    s,a,b,inl=best
    a,b=np.polyfit(x[inl],y[inl],1)
    return a,b,inl
def locate_line(mix, src):
    Fm,Ft=CC.bandpow(mix),CC.bandpow(src)
    hits,_=CC.locate(Fm,Ft,chunk_s=6.0,hop_s=3.0)
    h=hits[hits[:,3]>6.0]
    a,b,inl=ransac_line(h)
    xs=h[inl,1]
    return dict(a=a,b=b,n=int(inl.sum()),mix_lo=float(xs.min()),mix_hi=float(xs.max()),ntot=len(h))
if __name__=='__main__':
    chunk=sys.argv[1]; out=sys.argv[2]; srcs=sys.argv[3:]
    mix=score._load(chunk)
    res=[]
    for s in srcs:
        r=locate_line(mix,score._load(s)); r['src']=s; res.append(r); print(r)
    json.dump(res,open(out+'.loc.json','w'))

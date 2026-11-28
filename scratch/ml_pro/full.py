import sys, json, numpy as np
sys.path.insert(0,'/workspace/mixes/protrans')
import score, diagnose_gap as D
SR=score.SR
ML='/workspace/mixes/src2/st/cb2sbJ-ii-I.wav'
def spec(y,i0,n):
    seg=y[i0:i0+n]
    if i0<0 or len(seg)<n: return None
    return np.log1p(np.abs(np.fft.rfft(seg*np.hanning(n)))[:n//5]*50)
def pick_copy(mix,src,a,b,lo,hi):
    n=int(2*SR); best=None
    for dt in (-155.8,0.0,155.8):
        cs=[]
        for t in np.arange(lo,hi,2.0):
            s=spec(src,int((a*t+b+dt)*SR),n); m=spec(mix,int(t*SR),n)
            if s is None: continue
            cs.append(np.corrcoef(s,m)[0,1])
        if cs and (best is None or np.mean(cs)>best[0]): best=(np.mean(cs),dt,len(cs))
    return best
def run(name, chunk, loc, partner_idx, off, hop_pad=(15,30)):
    mix=score._load(chunk); locs=json.load(open(loc)); ml=locs[0]; pr=locs[partner_idx]
    a,b=ml['a'],ml['b']
    sc=pick_copy(mix,score._load(ML),a,b,ml['mix_lo'],ml['mix_hi'])
    print(name,'copy pick (corr,dt,n)',sc)
    dt=sc[1]; b+=dt
    lo=max(0,ml['mix_lo']-hop_pad[0]); hi=min(len(mix)/SR, max(ml['mix_hi'],pr['mix_lo'])+hop_pad[1])
    t=0.5*(ml['mix_lo']+ml['mix_hi'])
    y_ml=D.place_source(ML,a*t+b,t,len(mix),rate=a); y_ml,l1=D.refine_lag(mix,y_ml)
    tp=0.5*(pr['mix_lo']+pr['mix_hi'])
    src_p=pr['src']
    y_p=D.place_source(src_p,pr['a']*tp+pr['b'],tp,len(mix),rate=pr['a']); y_p,l2=D.refine_lag(mix,y_p)
    i0,i1=int(lo*SR),int(hi*SR)
    g,rec,tt,hop=D.band_gains(mix[i0:i1],y_ml[i0:i1],y_p[i0:i1])
    out=dict(name=name,off=off,lo=lo,hi=hi,hop=hop,sr=SR,ml_line=dict(a=a,b=b,dt=dt),lag=[l1,l2],tt=(tt+lo).tolist(),
             gains={k:{d:np.asarray(v[d]).tolist() for d in v} for k,v in g.items()})
    json.dump(out,open(f'{name}.gains.json','w'))
    print('saved',name,lo,hi,'lags',l1,l2)
if __name__=='__main__':
    run(sys.argv[1],sys.argv[2],sys.argv[3],int(sys.argv[4]),float(sys.argv[5]))

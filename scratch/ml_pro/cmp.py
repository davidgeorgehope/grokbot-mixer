import sys, numpy as np, json
sys.path.insert(0,'/workspace/mixes/protrans')
import score, diagnose_gap as D
mix=score._load('PZ_3900.wav')
loc=json.load(open('maduk.loc.json'))
ml=loc[0]; a,b=ml['a'],ml['b']
src='/workspace/mixes/src2/st/cb2sbJ-ii-I.wav'
for name,dt in (('A',0.0),('C',155.8)):
    # source time at chunk t: a*t + b + dt ; place_source(track_t, mix_t, ...): pick mix_t=200
    t=200.0; tt=a*t+b+dt
    y=D.place_source(src, tt, t, len(mix), rate=a)
    y,lag=D.refine_lag(mix,y)
    # per-2s window spectral corr
    cs=[]
    for t0 in range(160,262,6):
        i0=int(t0*score.SR); i1=int((t0+6)*score.SR)
        m=np.abs(np.fft.rfft(mix[i0:i1]*np.hanning(i1-i0))); s=np.abs(np.fft.rfft(y[i0:i1]*np.hanning(i1-i0)))
        k=slice(0,len(m)//4)
        cs.append(float(np.corrcoef(np.log1p(m[k]*50),np.log1p(s[k]*50))[0,1]))
    print(name,'lag',lag,'mean',np.mean(cs),[round(c,2) for c in cs])

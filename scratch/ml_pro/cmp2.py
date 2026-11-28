import sys, numpy as np, json
sys.path.insert(0,'/workspace/mixes/protrans')
import score, diagnose_gap as D
SR=score.SR
mix=score._load('PZ_3900.wav')
loc=json.load(open('maduk.loc.json'))[0]; a,b=loc['a'],loc['b']
src=score._load('/workspace/mixes/src2/st/cb2sbJ-ii-I.wav')
def spec(y,i0,n):
    seg=y[i0:i0+n]; 
    if len(seg)<n: return None
    return np.log1p(np.abs(np.fft.rfft(seg*np.hanning(n)))[:n//5]*50)
n=int(2*SR)
rows=[]
for t in np.arange(165,255,2.0):  # chunk times
    ta=a*t+b; tc=ta+155.8
    sa=spec(src,int(ta*SR),n); sc=spec(src,int(tc*SR),n); m=spec(mix,int(t*SR),n)
    if sa is None or sc is None: continue
    cac=np.corrcoef(sa,sc)[0,1]; ca=np.corrcoef(sa,m)[0,1]; cc=np.corrcoef(sc,m)[0,1]
    rows.append((t,cac,ca,cc))
for r in rows: print('t %.0f srcA-vs-srcC %.2f  mix~A %.2f  mix~C %.2f  %s'%(r[0],r[1],r[2],r[3],'<<A' if r[2]-r[3]>.05 and r[1]<.9 else ('<<C' if r[3]-r[2]>.05 and r[1]<.9 else '')))

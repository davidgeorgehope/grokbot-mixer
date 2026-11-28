import sys, numpy as np, json
sys.path.insert(0,'/workspace/mixes/protrans')
import score
SR=score.SR
src=score._load('/workspace/mixes/src2/st/cb2sbJ-ii-I.wav')
n=int(2.76*SR)
def sp(y,t):
    i0=int(t*SR); s=y[i0:i0+n]
    if i0<0 or len(s)<n: return None
    return np.log1p(np.abs(np.fft.rfft(s*np.hanning(n)))[:n//5]*50)
# self-similarity of the source: drop1 bar t vs t+dt
for dt in (153.1,153.8,154.48,155.2,155.8):
    c=[np.corrcoef(sp(src,t),sp(src,t+dt))[0,1] for t in np.arange(70,160,2.76)]
    print(dt,round(np.mean(c),3))

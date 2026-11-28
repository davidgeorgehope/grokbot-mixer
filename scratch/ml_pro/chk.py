import sys,json,numpy as np
sys.path.insert(0,'/workspace/mixes/protrans')
import score
SR=score.SR
mix=score._load(sys.argv[1]); L=json.load(open(sys.argv[2]))[0]; a,b=L['a'],L['b']
src=score._load('/workspace/mixes/src2/st/cb2sbJ-ii-I.wav')
n=int(2.76*SR)
def sp(y,i0):
    s=y[i0:i0+n]; 
    if i0<0 or len(s)<n: return None
    return np.log1p(np.abs(np.fft.rfft(s*np.hanning(n)))[:n//5]*50)
t0,t1=float(sys.argv[3]),float(sys.argv[4])
for t in np.arange(t0,t1,2.76):
    m=sp(mix,int(t*SR)); 
    r=[]
    for off in (0,-4*1.379,4*1.379,-8*1.379,8*1.379,16*1.379):
        s=sp(src,int((a*t+b+off)*SR)); r.append(np.corrcoef(s,m)[0,1] if s is not None else np.nan)
    print('t %.1f ML bar %.1f  corr@0 %.2f  | shifted -4 +4 -8 +8 +16 bars: %s'%(t,(a*t+b-0.24)/1.3793,r[0],' '.join('%.2f'%x for x in r[1:])))

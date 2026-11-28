import sys, numpy as np, json
sys.path.insert(0,'/workspace/mixes/protrans')
import score
SR=score.SR
mix=score._load(sys.argv[1]); L=json.load(open(sys.argv[2]))[0]; a,b=L['a'],L['b']; lo,hi=float(sys.argv[3]),float(sys.argv[4])
src=score._load('/workspace/mixes/src2/st/cb2sbJ-ii-I.wav')
n=int(2.76*SR)
def sp(y,t):
    i0=int(t*SR); s=y[i0:i0+n]
    if i0<0 or len(s)<n: return None
    return np.log1p(np.abs(np.fft.rfft(s*np.hanning(n)))[:n//5]*50)
M={t:sp(mix,t) for t in np.arange(lo,hi,2.0)}
res=[]
for dt in list(np.arange(-3,3.01,0.2))+list(154.48+np.arange(-3,3.01,0.2))+list(-154.48+np.arange(-3,3.01,0.2)):
    c=[]
    for t,m in M.items():
        s=sp(src,a*t+b+dt)
        if s is not None: c.append(np.corrcoef(s,m)[0,1])
    res.append((np.mean(c),dt,len(c)))
res.sort(reverse=True)
for r in res[:6]: print('dt %.2f  mean corr %.3f  n %d'%(r[1],r[0],r[2]))
print('A(dt~0) best', max(r for r in res if abs(r[1])<4)[:2], ' C(+154) best', max([r for r in res if r[1]>100] or [(0,0)])[:2],' E(-154) best', max([r for r in res if r[1]<-100] or [(0,0)])[:2])

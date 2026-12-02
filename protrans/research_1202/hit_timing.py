"""Per-bar kick / snare hit timing vs the track's own grid (dry stretched source), sub-ms via parabolic peak interp."""
import sys,json,numpy as np,soundfile as sf
from scipy.signal import butter,sosfiltfilt,find_peaks
SR=44100;BEAT=60/174;BAR=4*BEAT
def env(y,lo,hi,hop=32):
  sos=butter(4,[lo,hi],'band',fs=SR,output='sos') if lo>0 else butter(4,hi,'low',fs=SR,output='sos')
  z=sosfiltfilt(sos,y);e=np.sqrt(np.convolve(z**2,np.ones(hop)/hop,'same'))[::hop]
  le=np.log1p(1000*e);return np.maximum(0,np.diff(le,prepend=le[0])),SR/hop
def hits(tid,bars,lo,hi):
  g=json.load(open(f'st/{tid}.json'));d=np.array(g['downs'])
  y,_=sf.read(f'st/{tid}.wav',dtype='float32',always_2d=True);y=y.mean(1)
  out={}
  for k in bars:
    a=int((d[k]-0.1)*SR);b=int((d[k]+BAR+0.1)*SR);e,fr=env(y[a:b],lo,hi)
    pk,pr=find_peaks(e,height=e.max()*0.35,distance=int(BEAT/4*fr))
    offs=[]
    for p in pk:
      t=a/SR+p/fr
      if 0<p<len(e)-1:
        den=e[p-1]-2*e[p]+e[p+1];t+=(0.5*(e[p-1]-e[p+1])/den/fr if den else 0)
      rel=(t-d[k])/(BEAT/4);n=round(rel)
      if 0<=n<16:offs.append((rel-n)*BEAT/4*1000)
    out[k]=(round(float(np.median(offs)),1) if offs else None,len(offs))
  return out
if __name__=='__main__':
  tid=sys.argv[1];b0,b1=map(int,sys.argv[2:4])
  for nm,lo,hi in [('kick',0,150),('snare',1500,5000)]:
    print(tid,nm,hits(tid,range(b0,b1),lo,hi))

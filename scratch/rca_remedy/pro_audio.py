import json,sys,numpy as np,soundfile as sf,glob,os
from scipy.signal import butter,sosfilt
BANDS={'hats':(6000,16000),'crack':(1000,5000),'highs':(2000,16000),'snare_body':(150,400),'mids':(150,2000),'kick':(40,120),'bass':(25,150)}
D=json.load(open('/workspace/mixes/protrans/replica/protrans_decisions.json'))
def perbar(y,sr,bs,nb):
    out={}
    for b,(lo,hi) in BANDS.items():
        z=sosfilt(butter(4,[lo,min(hi,sr/2-200)],'bandpass',fs=sr,output='sos'),y)
        out[b]=np.array([20*np.log10(np.sqrt(np.mean(z[int(i*bs):int((i+1)*bs)]**2))+1e-9) for i in range(nb)])
    return out
rows=[]
for p in glob.glob('/workspace/mixes/protrans/clips/*/*/pro.wav'):
    cid=os.path.basename(os.path.dirname(p))
    if cid not in D: continue
    d=D[cid]; y,sr=sf.read(p,always_2d=True); y=y.mean(1)
    meta=json.load(open(os.path.dirname(p)+'/meta.json'))
    bs=240/174*sr; nb=int(len(y)/bs)
    L=perbar(y,sr,bs,nb); e=d['in_entry_clip_bar']; g=d['out_gone_clip_bar']
    ov=list(range(max(e,0),min(g,nb)))
    solo=[i for i in range(nb) if i<e-1 or i>g+1]
    if len(solo)<3 or len(ov)<8: continue
    r=dict(id=cid,dj=d['dj'],ov=len(ov),nsolo=len(solo),in_rel_drop1=d['in_rel_drop1'])
    # restrict to overlap bars where outgoing still audible ~ whole overlap; also 16-bar-like central window
    for b in ('hats','highs','crack','mids','snare_body','kick','bass'):
        base=np.median(L[b][solo]); dd=L[b][ov]-base
        r[b+'_med']=float(np.median(dd)); r[b+'_max']=float(np.max(dd)); r[b+'_p90']=float(np.percentile(dd,90))
    rows.append(r)
json.dump(rows,open('pro_audio_rows.json','w')); print(len(rows))
def q(k): x=np.array([r[k] for r in rows]); return np.round(np.percentile(x,[10,25,50,75,90]),1)
for b in ('hats','highs','crack','mids','snare_body','kick','bass'): print(b,'med-over-overlap rise vs solo (dB) P10/25/50/75/90',q(b+'_med'),' | max-bar rise',q(b+'_max'))

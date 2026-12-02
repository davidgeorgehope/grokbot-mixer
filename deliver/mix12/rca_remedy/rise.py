import json,numpy as np,soundfile as sf
from scipy.signal import butter,sosfilt
from lane_stats import lane,db
SR=44100; BAR=240/174
BANDS={'hats':(6000,16000),'crack':(1000,5000),'highs':(2000,16000),'snare_body':(150,400),'mids':(150,2000)}
def perbar(y,b0,nb):
    out={}
    for k,(lo,hi) in BANDS.items():
        z=sosfilt(butter(4,[lo,min(hi,SR/2-200)],'bandpass',fs=SR,output='sos'),y)
        out[k]=np.array([20*np.log10(np.sqrt(np.mean(z[int(i*BAR*SR):int((i+1)*BAR*SR)]**2))+1e-9) for i in range(nb)])
    return out
def run(meta_p,wav_p,dd_p,tag):
    m=json.load(open(meta_p)); dd=json.load(open(dd_p)); res=[]
    bs=m['bar_sec']
    for r in dd:
        if r['L']!=16 or r['both_drop_highs_full']==0: continue
        t=m['trans'][r['i']]; s,e=int(t['start_bar']),int(t['end_bar']); b0=s-10; nb=(e+10)-b0
        y,_=sf.read(wav_p,start=int(b0*bs*SR),frames=int(nb*bs*SR),always_2d=True); y=y.mean(1)
        # use meta bar_sec exactly
        global BAR; BAR=bs
        L=perbar(y,b0,nb)
        solo_pre=list(range(0,8)); solo_post=list(range(nb-8,nb)) # 10 bars before start..., 10 after end
        o=r['both_drop_highs_full']
        # dense bars: take the blend-relative bars from lanes
        A=B=None
        for d in m['decks']:
            if d['id']==t['a'] and d['start_bar']<=s<d['end_bar']+1: A=d
            if d['id']==t['b'] and abs(d['start_bar']-s)<2: B=d
        dense=[]
        for mb in range(s,e):
            bars=np.array([mb+.5]); ha=db(lane(A,'gain',bars))[0]+db(lane(A,'high',bars))[0]; hb=db(lane(B,'gain',bars))[0]+db(lane(B,'high',bars))[0]
            if ha>-6 and hb>-6: dense.append(mb-b0)
        row=dict(mix=tag,i=r['i'],a=r['a'],b=r['b'],n_dense=len(dense))
        for k in BANDS:
            ref=max(np.median(L[k][solo_pre]),np.median(L[k][solo_post]))
            row[k+'_rise']=float(np.median(L[k][dense]-ref))
        res.append(row)
    return res
if __name__=='__main__':
    allr=[]
    allr+=run('/workspace/mixes/src2/mix12_meta.json','/workspace/mixes/src2/mix12_raw.wav','dd_mix12.json','mix12')
    allr+=run('/workspace/mixes/src2/mix11_d_meta.json','/workspace/mixes/src2/mix11_d_raw.wav','dd_mix11v4.json','mix11v4')
    json.dump(allr,open('rise_rows.json','w'))
    for r in allr: print(r['mix'],r['i'],r['a'][:6],'>',r['b'][:6],'dense',r['n_dense'],' '.join(f"{k}{r[k+'_rise']:+.1f}" for k in BANDS))

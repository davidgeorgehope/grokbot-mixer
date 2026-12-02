import numpy as np, soundfile as sf, json, sys
sys.path.insert(0,'/workspace/mixes/src2')
from drum_ana import *
import band_eq as BE
M=json.load(open('/workspace/mixes/src2/mix12_meta.json'))
def src_perbar(id,bars,lo,hi):
    g=json.load(open(f'/workspace/mixes/src2/st/{id}.json')); d0=g['downs'][0]
    y,_=sf.read(f'/workspace/mixes/src2/st/{id}.wav'); y=y.mean(1); z=band(y,lo,hi); out=[]
    for s in bars:
        a=int((d0+s*BAR)*SR); out.append(20*np.log10(np.sqrt(np.mean(z[a:a+int(BAR*SR)]**2))+1e-9))
    return np.array(out)
def deck_gains(tag,id,lo,hi):
    D=[d for d in M['decks'] if d['id']==id and abs(d['start_bar']-(1440 if id=='04459SswOpM' else 1600))<1][0]
    y,_=sf.read(f'/workspace/mixes/scratch/rca_remedy/{tag}_{id}.wav'); y=y.mean(1); z=band(y,lo,hi); rend=perbar_db(z)
    bars=[]; 
    for k in range(NB):
        mb=S0+k; j=mb-D['start_bar']
        bars.append(D['full_map'][j][0] if 0<=j<len(D['full_map']) else None)
    sp=np.array([src_perbar(id,[b],lo,hi)[0] if b is not None else np.nan for b in bars])
    diff=rend-sp
    # reference scale from bars where deck is unprocessed solo
    solo=[k for k in range(NB) if bars[k] is not None and ((id=='04459SswOpM' and S0+k<1600) or (id!='04459SswOpM' and S0+k>=1617))]
    sc=np.nanmedian(diff[solo]); g=diff-sc
    g[[k for k in range(NB) if bars[k] is None]]=-90.0
    return g
def dl_for(tag):
    dl={}
    for nm,(lo,hi) in (('all',(25,16000)),('bass',(25,150)),('mids',(150,2000)),('highs',(2000,16000))):
        dl[nm]={'a':list(deck_gains(tag,'04459SswOpM',lo,hi)),'b':list(deck_gains(tag,'sObzaBqaBRQ',lo,hi))}
    dl['n_bars']=NB; return dl
if __name__=='__main__':
    tag=sys.argv[1]; dl=dl_for(tag); json.dump(dl,open(f'{tag}_dl.json','w'))
    for nm in ('all','bass','mids','highs'):
        print(nm,'A',[round(x) for x in dl[nm]['a'][14:34]]); print(nm,'B',[round(x) for x in dl[nm]['b'][14:34]])
    m=BE.measure_levels(dl); print(json.dumps({k:v for k,v in m.items() if k in('blend_start','blend_end','blend_bars','bass_both_full_bars','move_order')}))
    for b in ('fader','bass','mids','highs'): print(b,{k:m[b][k] for k in ('in_arrive_frac','out_cut_frac','out_gone_frac','both_bars','both_full_bars','both_aud_bars','out_eq_early_db','out_eq_late_db','in_eq_early_db','in_hold_db')})

import json, os, sys, numpy as np
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
ROOT='/workspace/mixes'; sys.path.insert(0, ROOT+'/protrans/replica'); sys.path.insert(0, ROOT+'/src2')
import deckclash_1119 as D1, deckdrift_1119 as DD, diag_offset_v2 as V2
R=np.load(ROOT+'/scratch/rca1128/raw_decks.npz'); A=R['A'].astype(np.float32); B=R['B'].astype(np.float32); s0=int(R['s0'])
eA,eB=D1.kick_env(A),D1.kick_env(B); n=len(A)//int(D1.BS)
v2=V2.deck_offsets(eA,eB,n,176-s0,192-s0,s0); print(json.dumps({k:v for k,v in v2.items() if k!='bars'})); print(v2['bars'])
old=np.load(ROOT+'/scratch/rca1128/ours_offs.npy')   # 177..185 (EQ'd decks, as in daily_diag)
fig,ax=plt.subplots(3,1,figsize=(11,10))
a=ax[0]; a.axhspan(-172,-140,color='orange',alpha=.25); a.axhspan(140,172,color='orange',alpha=.25)
a.plot(np.arange(177,186),old,'ko-',label='ours, as plotted in the diagnostic (EQ-ed decks, argmax of kick+snare xcorr)')
pro=[-81,-32,-15,102,96,12,12,20,-142,160,-26,-26,-6,-6,-6,-12,-6,6,6,-160,-20,-163]
a2=a.twiny(); a2.plot(np.arange(22,44),pro,'s--',color='tab:green',label='PRO, same measure on its raw placed decks (x = pro clip bar, top axis)'); a2.set_xlim(22-(177-176)*0+0-0,22+ (192-168)) 
a.set_xlim(168,192+2); a2.set_xlim(22-9,22+(194-177)+0)
h1,l1=a.get_legend_handles_labels(); h2,l2=a2.get_legend_handles_labels(); a.legend(h1+h2,l1+l2,fontsize=7,loc='lower left')
a.set_ylabel('ms'); a.set_title('1. The panel that said "~150 ms, near half a beat": the same measure swings just as hard on the PRO decks, so it is flat/edge-hitting, not proof of flamming',fontsize=9)
a=ax[1]; bs=v2['bars']; xs=[b[0] for b in bs]
la=[np.nan if b[1] is None else b[1] for b in bs]; lb=[np.nan if b[2] is None else b[2] for b in bs]
a.axhspan(-30,30,color='green',alpha=.12,label='+-30 ms (below audible flam)'); a.plot(xs,la,'o-',color='tab:blue',label='A vs its own solo beat grid'); a.plot(xs,lb,'o-',color='tab:red',label='B vs its own solo beat grid')
a.axvspan(176,192,color='orange',alpha=.07); a.set_ylim(-60,60); a.set_xlim(168,194); a.legend(fontsize=7); a.set_ylabel('ms (gaps = too uncertain)')
a.set_title(f"2. Honest measure (raw decks vs own solo grid, confident bars only): B minus A = {v2['median_ms']} ms median, worst half {v2['worst_half_ms']} ms",fontsize=9)
a=ax[2]; rr=[r for k,l,r in DD.per_bar(eA,range(8,24),D1.fold_profile(eA,range(0,8)))]; rb=[r for k,l,r in DD.per_bar(eB,range(8,24),D1.fold_profile(eB,range(25,38)))]
a.bar(np.arange(176,192)-.2,rr,.4,color='tab:blue',label='A: how well the bar matches its own grid (r)'); a.bar(np.arange(176,192)+.2,rb,.4,color='tab:red',label='B (r)'); a.axhline(V2.RMIN,color='k',ls='--',label='confidence floor 0.15'); a.set_xlim(168,194); a.legend(fontsize=7); a.set_xlabel('mix bar')
a.set_title('3. Measurement confidence per overlap bar (low r = the offset reading is not trustworthy)',fontsize=9)
plt.tight_layout(); plt.savefig(ROOT+'/deliver/protrans/diagnostics/rca_2026-11-28_offset.png',dpi=110); print('png ok')

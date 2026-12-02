import numpy as np, json, matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
R=np.load('full_ana.npy',allow_pickle=True).item(); P=json.load(open('pro_metrics.json'))
refB={b:np.median(R['B'][b][33:40]) for b in ('kick','snare_body','crack','hats','mids','highs','bass')}
bars=np.arange(1596,1620)
fig,ax=plt.subplots(3,2,figsize=(15,13))
a=ax[0,0]
for b,c in (('hats','tab:red'),('crack','tab:orange'),('snare_body','tab:green'),('kick','tab:blue')):
    ga=[(R['A'][b][k-1584]-R['A'][b][k-1584-16]) if k>=1600 else 0.0 for k in bars]; a.plot(bars,ga,c,label=f'In Your Eyes {b}')
a.axvspan(1600,1616,alpha=.1,color='orange'); a.set_title('In Your Eyes (outgoing) gain vs its own solo pass (dB):\nhats +6, crack +3.5, snare body -5.5; fader at 0 until 1614',fontsize=9); a.legend(fontsize=7); a.set_ylim(-35,10)
a=ax[0,1]
for b,c in (('hats','tab:red'),('crack','tab:orange'),('snare_body','tab:green'),('kick','tab:blue')):
    a.plot(bars,[R['B'][b][k-1584]-refB[b] for k in bars],c,label=f'Remedy {b}')
a.axvspan(1600,1616,alpha=.1,color='orange'); a.set_title('Remedy (incoming) level vs its solo level (dB): near full by 1602, full kit from 1607',fontsize=9); a.legend(fontsize=7); a.set_ylim(-35,10)
a=ax[1,0]
for b,c in (('hats','tab:red'),('crack','tab:orange'),('highs','tab:purple')):
    a.plot(bars,[R['mix'][b][k-1584]-np.median(R['A'][b][0:16]) for k in bars],c,label=f'mix {b} vs In Your Eyes solo')
a.axvspan(1600,1616,alpha=.1,color='orange'); a.axhline(0,color='k',lw=.5); a.set_title('rendered mix: highs/hats/crack over solo level: +6.5 dB for 7 bars (1607-1613)',fontsize=9); a.legend(fontsize=7)
L12=json.load(open('lane_mix12.json')); L11=json.load(open('lane_mix11_v4.json'))
lab=['pro 12-20 bar\n(N=94)','pro drop>drop\n<=24 bar (N=29)','Mix 12\n16-bar (N=13)','Mix 11 v4 (loved)\n16-bar (N=13)']
a=ax[1,1]
vals=[[p['all_both_full'] for p in P if 12<=p['L']<=20],[p['all_both_full'] for p in P if p['osec']=='drop' and p['isec']=='drop' and p['L']<=24],[r['all_both_full'] for r in L12 if r['L']==16],[r['all_both_full'] for r in L11 if r['L']==16]]
a.boxplot(vals,tick_labels=lab,showfliers=False); a.axhline(7,color='r',ls='--',label='this blend: 7'); a.legend(); a.set_title('bars with BOTH decks within 6 dB of full (fader)',fontsize=9)
a=ax[2,0]
x1=[p['highs_out_eq_overlap'] for p in P if 12<=p['L']<=20 and p['highs_out_eq_overlap'] is not None]
a.hist(x1,bins=20,color='gray'); a.axvline(6,color='r',ls='--',label='Mix 12 and Mix 11 v4, every 16-bar blend: +6.0'); a.axvline(np.median(x1),color='k',label=f'pro median {np.median(x1):.1f}'); a.legend(fontsize=8); a.set_title('outgoing highs vs outgoing fader during overlap, pro 12-20 bar (N=93)',fontsize=9)
a=ax[2,1]
vals=[[p['all_out_cut_frac'] for p in P if p['all_out_cut_frac'] is not None and 12<=p['L']<=20],[p['all_out_cut_frac'] for p in P if p['all_out_cut_frac'] is not None and p['osec']=='drop' and p['isec']=='drop' and p['L']<=24],[r['all_out_cut_frac'] for r in L12 if r['L']==16],[r['all_out_cut_frac'] for r in L11 if r['L']==16]]
a.boxplot(vals,tick_labels=lab,showfliers=False); a.axhline(0.875,color='r',ls='--',label='this blend 0.88'); a.legend(); a.set_title('where in the blend the outgoing channel first drops below -6 dB (0=start, 1=end)',fontsize=9)
plt.tight_layout(); plt.savefig('/workspace/mixes/deliver/mix12/rca_remedy/rca_remedy_drums.png',dpi=85)

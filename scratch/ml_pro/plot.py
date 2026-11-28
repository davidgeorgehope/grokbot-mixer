import json,sys,numpy as np
sys.path.insert(0,'/workspace/mixes/protrans')
import score
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
SR=score.SR; BAR=240/174
sec=json.load(open('/workspace/mixes/src2/st/cb2sbJ-ii-I.sections.json'))
cfg=[('maduk','PZ_3900.wav','Maduk, Liquicity Lunar set 2025 (ML in at tracklist 1:07:36, out to Miles Apart 1:09:23)',257.5),
     ('netsky','NK_2100.wav','Netsky, Hospital Classics livestream (ML to Whistle Song)',238.0)]
fig,axs=plt.subplots(2,1,figsize=(13,9))
stats={}
for ax,(name,wav,title,ml_end) in zip(axs,cfg):
    d=json.load(open(f'{name}.gains.json')); tt=np.array(d['tt']); a=d['ml_line']['a']; b=d['ml_line']['b']
    bar=lambda t:(a*t+b-0.24)/BAR
    x=bar(tt)
    mix=score._load(wav)
    # master level per 0.5 bar
    ts=np.arange(tt[0],tt[-1],BAR/2); lv=[20*np.log10(np.sqrt((mix[int(t*SR):int((t+BAR/2)*SR)]**2).mean())+1e-9) for t in ts]
    xs=bar(ts)
    for (s,e,c,l) in [(0,48,'#dddddd','intro'),(48,128,'#cfe8cf','drop 1'),(128,144,'#f4c7c3','breakdown'),(144,156,'#fbe3b0','drums+bass only'),(156,160,'#eeeeee','build'),(160,224,'#cfe8cf','drop 2'),(224,242,'#dddddd','outro')]:
        ax.axvspan(s,e,color=c,alpha=.6,lw=0); ax.text((s+e)/2,1.02,l,ha='center',va='bottom',fontsize=8,transform=ax.get_xaxis_transform())
    ga=np.array(d['gains']['all']['a']); gb=np.array(d['gains']['all']['b'])
    gl=np.array(d['gains']['bass']['a']); gpl=np.array(d['gains']['bass']['b'])
    ok=tt<=ml_end
    ax.plot(x[ok],ga[ok],'k',lw=2,label='Memory Lane gain (all)')
    ax.plot(x[~ok],ga[~ok],'k:',lw=1,alpha=.3,label='fit unreliable after ML leaves')
    ax.plot(x[ok],gl[ok],'b',lw=1.2,label='Memory Lane gain (bass band)')
    ax.plot(x,gb,'r',lw=2,label='next track gain (all)')
    ax.plot(x,gpl,'m',lw=1,label='next track gain (bass band)')
    ax.set_ylim(0,2.4); ax.set_ylabel('fitted deck gain')
    a2=ax.twinx(); a2.plot(xs,lv,color='gray',lw=1,alpha=.8); a2.set_ylabel('master level dB (gray)'); a2.set_ylim(-30,-5)
    ax.set_xlim(30,150); ax.set_xlabel('Memory Lane source bar (our bar numbering)'); ax.set_title(title,fontsize=10,pad=18)
    ax.legend(loc='upper right',fontsize=7)
    # stats
    ml_bar_end=bar(ml_end); 
    nxt=np.where(gb>0.15)[0]; 
    lvl=np.array(lv); steps=[]
    for i in range(8,len(lvl)):
        steps.append((float(np.median(lvl[i-8:i-2])-lvl[i]),float(xs[i])))
    mx=max(s for s in steps if xs[steps.index(s)]>=bar(ml_end)-30 and xs[steps.index(s)]<=bar(ml_end)+10)
    stats[name]=dict(ml_last_bar=float(ml_bar_end),partner_first_bar=float(x[nxt[0]]),partner_gain_gt_half_bar=float(x[np.where(gb>0.4)[0][0]]),max_master_step_db=round(mx[0],1),step_bar=round(mx[1],1))
plt.tight_layout(); plt.savefig('/workspace/mixes/deliver/mix11_ml/pro/pro_memory_lane_decks.png',dpi=110)
print(json.dumps(stats,indent=1))

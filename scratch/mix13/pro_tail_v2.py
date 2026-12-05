"""Pro rate of the tail-drop test's condition on deck_levels (pro deck gain per bar from deck_sep), with noise controls.
cond: bar-to-bar drop >6 dB while the deck is within 20 dB of its pre-blend level. Variants: raw, persistent (next 2 bars stay down), and
the noise baseline (same rule for upward >6 dB jumps, which a real fade never makes)."""
import json,glob,sys,numpy as np
sys.path.insert(0,'.'); import pro_exclusions
ex=pro_exclusions.excluded_ids(force=True)
R=dict(n=0,raw=0,persist=0,persist_ex=0,up=0,up_persist=0); mags=[]
for f in glob.glob('corpus_v2/features/*.json'):
    d=json.load(open(f))
    if d['id'] in ex or d.get('error') or not d.get('deck_levels'): continue
    a=np.array(d['deck_levels']['all']['a'],float); b=np.array(d['deck_levels']['all']['b'],float)
    if len(a)<12 or not np.isfinite(a[:4]).all(): continue
    a=np.maximum(a,-80); b=np.maximum(b,-80)
    R['n']+=1; ref=np.median(a[:4]); hit=dict(raw=0,persist=0,persist_ex=0,up=0,up_persist=0); worst=0
    for k in range(1,len(a)-2):
        st=a[k]-a[k-1]
        if a[k-1]-ref>-20 and st<-6:
            hit['raw']=1
            if max(a[k+1],a[k+2])<=a[k]+3:   # stays down: a real cut, not a one-bar separation blip
                hit['persist']=1; worst=min(worst,st)
                full=b[k]>=np.median(b[min(len(b)-1,k+4):])-3; phrase=(k%8==0 or k%8>=6)
                if not(phrase and full): hit['persist_ex']=1
        if a[k-1]-ref>-20 and st>6:
            hit['up']=1
            if min(a[k+1],a[k+2])>=a[k]-3: hit['up_persist']=1
    for x in hit: R[x]+=hit[x]
    if hit['persist']: mags.append(worst)
n=R['n']; out={k:(round(v/n,4) if k!='n' else v) for k,v in R.items()}
m=np.array(mags); out['persist_drop_db_pcts']={p:round(float(np.percentile(m,p)),1) for p in (5,25,50,75,95)} if len(m) else None
print(json.dumps(out,indent=1))

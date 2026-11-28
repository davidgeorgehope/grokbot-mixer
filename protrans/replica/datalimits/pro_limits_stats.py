"""DATA_LIMITS pro tables (2026-11-28). corpus_v2 features, 1339 pro transitions. No hand thresholds: every number is a pro rate or
a pro per-mix p5 (= the 'pro p95' rule used for RIDE_FRAC). Writes data_limits_pro.json, read by src2/data_limits.py."""
import json, glob, collections, numpy as np
F='/workspace/mixes/protrans/corpus_v2/features/*.json'
LENS=[8,16,24,32]                       # the engine's blend lengths; pro overlap snapped to the nearest
SKIP_BINS=[0,16,32,48,64,96]            # bars of the outgoing's music left unplayed after the blend (engine: e_max-e), 16-bar phrases
INTRO_BKT=[16,32,64]                    # incoming intro length (bars before drop1) buckets: <=16, <=32, <=64, >64
# like-for-like: pro overlap_bars is real_blend's 'both decks within 12 dB of their p95' span. Our equal-power crossfader of X bars
# measures ENG_OV[X] bars on the same rule (35 rendered blends, nightly_1128 metas: X=8 -> 3.86, X=16 -> 10.14, ratio 0.63 used for 24/32).
ENG_OV={8:3.86,16:10.14,24:24*0.634,32:32*0.634}
def snap(v,grid): return min(grid,key=lambda g:abs(ENG_OV[g]-v))
def skbin(v): return max([b for b in SKIP_BINS if b<=max(0,v)])
def ibkt(d1): return sum(d1>t for t in INTRO_BKT)
rows=[]
for p in glob.glob(F):
    d=json.load(open(p)); pd=d.get('pro_decision') or {}
    sa=(d.get('track_a') or {}).get('sections'); sb=(d.get('track_b') or {}).get('sections')
    if d.get('error') or not sa or not sb or pd.get('outgoing_exit_bar') is None or not d.get('overlap_bars'): continue
    ov=float(d['overlap_bars']); ex=float(pd['outgoing_exit_bar']); cue=float(pd['incoming_cue_bar'] or 0)
    end=ex+ov; me=sa.get('music_end') or sa['n_bars']; d1=sb.get('drop1') or 0
    rows.append(dict(mix=d['mix_id'],X=snap(ov,LENS),ov=ov,skip=skbin(me-end),outro=end>=(sa.get('outro_start') or sa['n_bars']),
                     land=abs(cue+ov-d1)<=8,ib=ibkt(d1)))
n=len(rows); print('pro rows',n)
def dist(rs,key,vals,prior=None,alpha=0):
    c=collections.Counter(r[key] for r in rs); tot=len(rs)+alpha
    return {str(v):(c[v]+alpha*(prior[str(v)] if prior else 0))/tot for v in vals}
len_all=dist(rows,'X',LENS); skip_all=dist(rows,'skip',SKIP_BINS)
ALPHA=20   # Dirichlet pseudo-count toward the marginal (a bucket needs ~20 pro blends before its own shape dominates)
len_by_intro={str(k):dist([r for r in rows if r['ib']==k],'X',LENS,len_all,ALPHA) for k in range(len(INTRO_BKT)+1)}
n_by_intro={str(k):sum(r['ib']==k for r in rows) for k in range(len(INTRO_BKT)+1)}
by_mix=collections.defaultdict(list)
for r in rows: by_mix[r['mix']].append(r)
mixes=[v for v in by_mix.values() if len(v)>=8]
of=[np.mean([r['outro'] for r in v]) for v in mixes]; df=[np.mean([r['land'] for r in v]) for v in mixes]
out=dict(n=n,lens=LENS,skip_bins=SKIP_BINS,intro_bkt=INTRO_BKT,alpha=ALPHA,len_all=len_all,len_by_intro=len_by_intro,n_by_intro=n_by_intro,
  skip_all=skip_all,overlap_q={str(q):round(float(np.quantile([r['ov'] for r in rows],q)),1) for q in (.1,.25,.5,.75,.9)},
  outro_rate=float(np.mean([r['outro'] for r in rows])),land_rate=float(np.mean([r['land'] for r in rows])),
  n_mixes=len(mixes),outro_frac_p5=float(np.quantile(of,.05)),land_frac_p5=float(np.quantile(df,.05)),
  outro_frac_q={str(q):round(float(np.quantile(of,q)),3) for q in (.05,.25,.5,.75)},land_frac_q={str(q):round(float(np.quantile(df,q)),3) for q in (.05,.25,.5,.75)},
  eng_ov=ENG_OV,definition='X = engine length whose measured overlap (ENG_OV) is nearest the pro overlap_bars; skip = music_end - (exit+overlap) in 16-bar bins; outro = blend end >= outro_start; land = |cue+overlap-drop1|<=8; per-mix fractions over mixes with >=8 blends')
json.dump(out,open('data_limits_pro.json','w'),indent=1); print(json.dumps({k:v for k,v in out.items() if k!='definition'},indent=1))

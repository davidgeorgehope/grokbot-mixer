import json,sys,numpy as np
sys.path.insert(0,'/workspace/mixes/hillclimb');sys.path.insert(0,'/workspace/mixes/hc_render')
import overlay as OV,render_checks as RC
c=OV.load('/workspace/mixes/hillclimb/data/overlay')
bd=json.load(open('/workspace/mixes/hillclimb/data/band_rows.json'));sp=json.load(open('/workspace/mixes/hillclimb/split.json'))['assign']
V=np.array([[np.nan if v is None else v for v in r['v']] for r in bd['rows']],float)
tr=np.array([sp[r['mix']]=='train' for r in bd['rows']]);med=np.nanmedian(V[tr],0)
def run(use_xc):
    R=[]
    for i,r in enumerate(bd['rows']):
        if sp[r['mix']]!='heldout' or r['id'] not in c: continue
        k=c[r['id']];v=np.where(np.isnan(V[i]),med,V[i]);xc=None if (not use_xc or k['xc'] is None) else k['xc']-k['je']
        R.append(RC.violations(v,r['blend_bars'],k['ob'],k['ib'],k['A'][0],k['B'][0],xc))
    return R
for u in (False,True):
    R=run(u);print('use pro xc',u,len(R))
    for ch in RC.CHECKS:
        a=np.array([x[ch] for x in R]);print(f'  {ch:12s} pass {np.mean(a<=1e-9):.3f} q50/90/95/max',np.round(np.percentile(a,[50,90,95,100]),3))

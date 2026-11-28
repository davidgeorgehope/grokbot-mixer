#!/usr/bin/env python3
"""N1 level step (guardrails.py formula) evaluated at the listed entry time and within +-N bars of it (tracklist timing slack).
Writes he/results_n1.json: sid -> list of dict(t, step_at, step_max_pm1bar, step_max_pm2bar, step_max_pm4bar)."""
import json, re, subprocess, numpy as np, sys
B=json.load(open('/workspace/mixes/he/blind/boundaries.json'));out={};BAR=4*60/174
for sid,b in B.items():
    o=subprocess.run(['ffmpeg','-nostats','-i',f'/workspace/mixes/he/blind/{sid}.wav','-af','ebur128','-f','null','-'],capture_output=True,text=True).stderr
    L=np.array([(float(x),float(m)) for x,m in re.findall(r't:\s*([\d.]+)\s+TARGET.*?M:\s*(-?[\d.]+|-inf)',o.replace('-inf','-120'))]);tL,Mo=L[:,0],L[:,1]
    def step(at):
        i=int(np.searchsorted(tL,at))
        if i<10 or i+10>len(Mo):return None
        return float(np.median(Mo[i+2:i+10])-np.median(Mo[max(0,i-8):i]))
    rows=[]
    for te in b['entries']:
        r=dict(t=te,step_at=step(te))
        for n in (1,2,4):
            v=[abs(x) for x in (step(te+k*BAR/4) for k in range(-4*n,4*n+1)) if x is not None]
            r[f'max_pm{n}bar']=max(v) if v else None
        rows.append(r)
    out[sid]=rows;print(sid,len(rows),flush=True)
json.dump(out,open('/workspace/mixes/he/results_n1.json','w'),indent=1)

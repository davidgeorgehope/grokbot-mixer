#!/usr/bin/env python3
"""Aggregate blind-harness results. Reads the key LAST (only to label sets pro/ours)."""
import json, glob, collections, numpy as np, sys
R='/workspace/mixes/he'
res={json.load(open(f))['sid']:json.load(open(f)) for f in glob.glob(f'{R}/results/*.json')}
# documented exclusion: one pro source file has ~2 min of digital silence (dead air in the upload, not a mixing event)
GAP={'set_06fe':(2715,2845)}
for s,(a0,a1) in GAP.items():
    res[s]['events']=[e for e in res[s]['events'] if not (a0<=e['t']<=a1 and e['check'] in('E1','E2','E4','energy_drop','abrupt_cut','C1','N1_window'))]
    res[s]['entries']=[e for e in res[s]['entries'] if not (a0-60<=e['t']<=a1+45)]
    res[s]['n_entries']=len(res[s]['entries'])
# ---- MC-dip + anomaly-quarantine exclusion (AGG_MC=1): events inside an MC dip (+-5 s) and entries whose -45..+60 s window touches one are dropped; hours shrink by the dip time;
#      sets on protrans/results/quarantine.json are dropped whole. Without AGG_MC the numbers are the original blind-eval ones.
import os
MC=os.environ.get('AGG_MC')=='1';SUF='_mc' if MC else '';MCINFO={}
if MC:
    _key=json.load(open('/workspace/private/harness_eval_key.json'))
    _dips=json.load(open('/workspace/mixes/protrans/results/mc_dips.json'))['mixes']
    _q=json.load(open('/workspace/mixes/protrans/results/quarantine.json'))['quarantined'] if os.path.exists('/workspace/mixes/protrans/results/quarantine.json') else {}
    for s in list(res):
        k=_key[s];vid=os.path.basename(k['src']).split('.')[0]
        if k['kind']=='pro' and vid in _q: MCINFO[s]=dict(quarantined=True);del res[s];continue
        if k['kind']!='pro': continue
        D=[(d['t0']-k['skip']-5,d['t1']-k['skip']+5) for d in _dips.get(vid,{}).get('dips',[])]
        ev0=len(res[s]['events']);en0=len(res[s]['entries'])
        res[s]['events']=[e for e in res[s]['events'] if not any(e['t']<b and e['t_end']>a for a,b in D)]
        res[s]['entries']=[e for e in res[s]['entries'] if not any(e['t']-45<b and e['t']+60>a for a,b in D)]
        res[s]['n_entries']=len(res[s]['entries']);res[s]['hours']=round(res[s]['hours']-sum(min(b,res[s]['info']['dur_s'])-max(a,0) for a,b in D if b>0 and a<res[s]['info']['dur_s'])/3600,3)
        res[s]['mc_dropped_entries']=en0-len(res[s]['entries'])
        MCINFO[s]=dict(dips=len(D),events_dropped=ev0-len(res[s]['events']),entries_dropped=en0-len(res[s]['entries']))
    _kept={(s,round(e['t'],2)) for s in res for e in res[s]['entries']}
n1={}
try: n1=json.load(open(f'{R}/results_n1.json'))
except: pass
key=json.load(open('/workspace/private/harness_eval_key.json'))
kind={s:key[s]['kind'] for s in res}
TH=dict(E1=6,E2=-35,E4_bars=8,N1=3.83,P1=-1.0,G1_abs=15,G1_jit=8,C1_bars=1,energy_drop=12.2,abrupt_cut=15)
PRE,POST=45,60
def win_events(r,chk):
    out=[]
    for e in r['entries']:
        te=e['t'];out.append([x for x in r['events'] if x['check']==chk and te-PRE<=x['t']<=te+POST])
    return out
def tempo_ok(r):
    b=r['info']['tempo_bpm_by_5min'];return bool(b) and abs(np.median(b)-174)<=0.6 and r['info']['g1_beatless_windows']/r['info']['g1_windows']<0.35
S={}
for grp in ('pro','ours'):
    ids=[s for s in res if kind[s]==grp];hrs=sum(res[s]['hours'] for s in ids);nw=sum(res[s]['n_entries'] for s in ids)
    g=dict(n_sets=len(ids),hours=round(hrs,2),n_windows=nw,checks={})
    for chk in ('E1','E2','E4','P1','energy_drop','abrupt_cut','C1','N1_window','G1','test_global_grid_no_drift'):
        c={}
        c['events']=sum(sum(1 for e in res[s]['events'] if e['check']==chk) for s in ids)
        c['per_hour']=round(c['events']/hrs,2)
        c['sets_with_event']=sum(1 for s in ids if any(e['check']==chk for e in res[s]['events']))
        if chk not in('P1','test_global_grid_no_drift','G1'):
            w=[len(x)>0 for s in ids for x in win_events(res[s],chk)];c['windows_with_event']=sum(w);c['window_rate']=round(sum(w)/max(1,len(w)),3)
        g['checks'][chk]=c
    # G1 only on tempo-applicable sets
    ap=[s for s in ids if tempo_ok(res[s])];g['grid_applicable_sets']=len(ap)
    g['G1_applicable']=dict(sets=len(ap),events_per_hour=round(sum(sum(1 for e in res[s]['events'] if e['check']=='G1') for s in ap)/max(1e-9,sum(res[s]['hours'] for s in ap)),2),
        sets_with_grid_fail=sum(1 for s in ap if any(e['check']=='test_global_grid_no_drift' for e in res[s]['events'])))
    # N1 exact-at-listed
    if n1:
        for k in ('step_at','max_pm1bar','max_pm2bar','max_pm4bar'):
            v=[abs(x[k]) for s in ids for x in n1.get(s,[]) if x.get(k) is not None and not (s in GAP and GAP[s][0]-60<=x['t']<=GAP[s][1]+45) and (not MC or (s,round(x['t'],2)) in _kept)]
            if v:g.setdefault('n1_exact',{})[k]=dict(n=len(v),median=round(float(np.median(v)),2),p90=round(float(np.percentile(v,90)),2),p95=round(float(np.percentile(v,95,method='higher')),2),over_3_83=round(float(np.mean(np.array(v)>TH['N1'])),3))
    # per-window metric distributions (p95 candidates)
    W=collections.defaultdict(list)
    for s in ids:
        for e,evs in zip(res[s]['entries'],[win_events(res[s],c) for c in ('E1',)][0]):
            pass
        for chk,field in (('E1','mag'),('E4','mag'),('energy_drop','mag'),('abrupt_cut','mag')):
            for evs in win_events(res[s],chk):
                W[chk].append(max([x['mag'] for x in evs],default=0.0))
        for e in res[s]['entries']:W['C1'].append(e['c1_longest_low_bars']);W['N1_window'].append(e['n1_maxstep_db'])
        for evs in win_events(res[s],'E2'):W['E2'].append(min([x['mag'] for x in evs],default=0.0))
    g['window_metric']={k:dict(n=len(v),p50=round(float(np.percentile(v,50)),2),p90=round(float(np.percentile(v,90)),2),p95=round(float(np.percentile(v,95,method='higher')),2),max=round(float(max(v)),2)) for k,v in W.items() if v}
    S[grp]=g
S['mc']=MCINFO
S['per_set']={s:dict(kind=kind[s],hours=res[s]['hours'],lufs=res[s]['info']['integrated_lufs'],tp=res[s]['info']['true_peak_dbtp'],tempo=res[s]['info']['tempo_bpm_by_5min'],grid_applicable=bool(tempo_ok(res[s])),
     events=dict(collections.Counter(e['check'] for e in res[s]['events']))) for s in res}
_d=lambda o:o.item() if hasattr(o,"item") else bool(o)
json.dump(S,open('/workspace/private/he_unblinded/summary_full'+SUF+'.json','w'),indent=1,default=_d)   # per-set rows carry the pro/ours label: private
S.pop('per_set');S['mc']={'pro_sets_affected':sum(1 for v in MCINFO.values() if v.get('dips') or v.get('quarantined')),'events_dropped':sum(v.get('events_dropped',0) for v in MCINFO.values()),'entries_dropped':sum(v.get('entries_dropped',0) for v in MCINFO.values()),'quarantined_sets':sum(1 for v in MCINFO.values() if v.get('quarantined'))} if MC else {};json.dump(S,open(f"{R}/summary{SUF}.json","w"),indent=1,default=_d)
print(json.dumps({k:v for k,v in S.items() if k!='per_set'},indent=1))

#!/usr/bin/env python3
"""Audio-only subset of the render QA, run on a master wav + a list of listed entry times. Knows nothing about the source.
usage: harness_blind.py <set_id> [--wav PATH] [--bounds he/blind/boundaries.json] [--out he/results]
Formulas are copies of src/guardrails.py (E1,E2,E4,P1,G1,N1 level-step,C1) and src/tests/checks.py + build_qa/test_release_mix.py
(energy drops, abrupt cuts, true peak, global grid). Thresholds are parsed out of guardrails.py (TH) and checks.py at run time,
so nothing is retyped. With no plan there are no 'intentional' excuses and no deck/phrase exemptions: every event counts."""
import os, sys, re, json, argparse, subprocess, ast
import numpy as np
ap=argparse.ArgumentParser();ap.add_argument('sid');ap.add_argument('--wav');ap.add_argument('--bounds',default='/workspace/mixes/he/blind/boundaries.json')
ap.add_argument('--out',default='/workspace/mixes/he/results');ap.add_argument('--maxmin',type=float,default=75)
a=ap.parse_args();os.makedirs(a.out,exist_ok=True)
WAV=a.wav or f'/workspace/mixes/he/blind/{a.sid}.wav'
os.environ.update(MIX_NAME=a.sid,MIX_WAV=WAV,MIX_MP3=WAV)
sys.path.insert(0,'/workspace/mixes/src/tests')
import checks as C, deckpair as P
G=open('/workspace/mixes/src/guardrails.py').read()
TH=eval(re.search(r'^TH=(dict\(.*?\))\s*#',G,re.M).group(1))
SR=44100;T=174.0;BEAT=60/T;BAR=4*BEAT;FR=22050/64;S16=BEAT/4
B=json.load(open(a.bounds))[a.sid];ENTRIES=B['entries'];dur_s=B['dur']
ts=lambda s:f"{int(s//60)}:{int(s%60):02d}"
ev=[]  # (check, t0, t1, magnitude, msg)
def add(chk,t0,t1,mag,msg):ev.append(dict(check=chk,t=round(t0,2),t_end=round(t1,2),mag=round(float(mag),2),msg=msg))
def runs(mask):
  i=0;n=len(mask)
  while i<n:
    if mask[i]:
      j=i
      while j<n and mask[j]:j+=1
      yield i,j;i=j
    else:i+=1
# ---- loudness series (ffmpeg ebur128, same as guardrails)
o=subprocess.run(['ffmpeg','-nostats','-i',WAV,'-af','ebur128=peak=true','-f','null','-'],capture_output=True,text=True).stderr
L=np.array([(float(x),float(m),float(s)) for x,m,s in re.findall(r't:\s*([\d.]+)\s+TARGET.*?M:\s*(-?[\d.]+|-inf)\s+S:\s*(-?[\d.]+)',o.replace('-inf','-120'))])
tL,Mo,St=L[:,0],L[:,1],L[:,2];dur=tL[-1]
summ=o[o.rfind('Summary'):];TP=float(re.search(r'Peak:\s+(-?[\d.]+)',summ.split('True peak')[1]).group(1));I=float(re.search(r'I:\s+(-?[\d.]+)',summ).group(1))
info=dict(dur_s=round(dur,1),integrated_lufs=I,true_peak_dbtp=TP)
# E1 / E2 / E4 / P1 (guardrails.py)
med30=np.array([np.median(St[max(0,i-150):i+150]) for i in range(len(St))])
for i,j in runs((St<med30-TH['E1_db'])&(tL>8)&(tL<dur-8)):
  k=i+int(np.argmin(St[i:j]));add('E1',tL[i],tL[j-1],med30[k]-St[k],f'3s loudness {St[k]:.1f} LUFS, {med30[k]-St[k]:.1f} dB under the 30s median')
for i,j in runs((Mo<TH['E2_lufs'])&(tL>5)&(tL<dur-5)):add('E2',tL[i],tL[j-1],Mo[i:j].min(),f'momentary down to {Mo[i:j].min():.1f} LUFS')
medall=float(np.median(St[(tL>45)&(tL<dur-45)]));info['median_short_term_lufs']=round(medall,2)
for i,j in runs((St<medall-TH['E4_db'])&(tL>45)&(tL<dur-45)):
  if tL[j-1]-tL[i]>TH['E4_bars']*BAR:add('E4',tL[i],tL[j-1],(tL[j-1]-tL[i])/BAR,f'{(tL[j-1]-tL[i])/BAR:.0f} bars >{TH["E4_db"]} dB under the set median {medall:.1f} (min {St[i:j].min():.1f})')
if TP>TH['P1_tp']:add('P1',0,dur,TP,f'true peak {TP} dBTP')
# G1 + global grid (beat phase on the 174 grid)
on,_=C.onset();ph=[];nb=int(dur/BAR)-2
for b in range(0,nb,2):
  seg=on[int(b*BAR*FR):int((b+2)*BAR*FR)];ph.append((b,P.beat_phase(seg,fr=FR,per=S16,nb=2)))
okp=[p for _,p in ph if p is not None];ref=float(np.median(okp));prev=None;g1abs=g1jit=0
for b,p in ph:
  if p is None:prev=None;continue
  dv=abs(((p-ref+S16*500)%(S16*1000))-S16*500)
  if dv>TH['G1_abs_ms']:add('G1',b*BAR,(b+2)*BAR,dv,f'master beats {dv:.0f} ms off the global grid');g1abs+=1
  if prev is not None and abs(p-prev)>TH['G1_jit_ms'] and min(abs(p-prev),S16*1000-abs(p-prev))>TH['G1_jit_ms']:add('G1',b*BAR,(b+2)*BAR,abs(p-prev),f'beat-phase jump {p-prev:+.0f} ms');g1jit+=1
  prev=p
info['g1_windows']=len(ph);info['g1_beatless_windows']=len(ph)-len(okp);info['g1_abs_fail_windows']=g1abs;info['g1_jump_windows']=g1jit
# test_global_grid_no_drift (checks.ref_phase / phase_ms, 8-bar step)
ref2=C.ref_phase();dev=[(b,abs(((p-ref2+43)%86.2)-43)) for b in range(0,len(C.bar_rms())-4,8) if (p:=C.phase_ms(b)) is not None]
bad=[d for b,d in dev if d>C.TOL_DRIFT_MS];info['global_grid_dev_windows']=len(dev);info['global_grid_bad_windows']=len(bad);info['global_grid_bad_frac']=round(len(bad)/max(1,len(dev)),3)
if len(bad)>len(dev)*0.03:add('test_global_grid_no_drift',0,dur,len(bad)/max(1,len(dev)),f'{len(bad)}/{len(dev)} windows >{C.TOL_DRIFT_MS} ms off the first-phase grid (limit 3%)')
# local tempo (info only): autocorr peak 165-180 on 5-min chunks
import librosa
y22=librosa.resample(C.audio(),orig_sr=SR,target_sr=22050);bp=[]
for k in range(0,len(y22)-22050*120,22050*300):
  oe=librosa.onset.onset_strength(y=y22[k:k+22050*300],sr=22050,hop_length=64);oe=oe-oe.mean();ac=np.correlate(oe,oe,'full')[len(oe)-1:];fps=22050/64
  lo,hi=int(60*fps/180),int(60*fps/165);j=lo+int(np.argmax(ac[lo:hi+1]));bp.append(60*fps/j)
info['tempo_bpm_by_5min']=[round(x,1) for x in bp]
# energy drops / abrupt cuts (checks.energy_events, no phrase excuse possible)
C.decks=lambda:[]
for e in C.energy_events():
  add('energy_drop',e['bar']*BAR,e['bar']*BAR+BAR,e['drop_db'],f"bar RMS drop {e['drop_db']} dB (cut={e['cut']})")
  if e['cut']:add('abrupt_cut',e['bar']*BAR,e['bar']*BAR+BAR,e['drop_db'],f"bar RMS drop {e['drop_db']} dB > {C.CUT_DB}")
# ---- per listed entry: N1 level-step proxy (max over candidate entry points near the listed time) + C1 groove
rows=[]
for te in ENTRIES:
  r=dict(t=te)
  steps=[]
  for tau in np.arange(te-45,te+15,BAR/2):   # 1/2-bar candidates
    i=int(np.searchsorted(tL,tau))
    if i<10 or i+10>len(Mo):continue
    pre=np.median(Mo[max(0,i-8):i]);post=np.median(Mo[i+2:i+10]);steps.append((abs(post-pre),tau))
  m=max(steps) if steps else (0,te);r['n1_maxstep_db']=round(float(m[0]),2);r['n1_at']=round(float(m[1]),1)
  if m[0]>TH['N1_db']:add('N1_window',m[1],m[1]+1,m[0],f'master level step {m[0]:.1f} dB within -45..+15 s of listed entry {ts(te)}')
  # C1 groove across the transition window [listed-4 bars .. listed+36 bars] (guardrails: s-4 .. max(e,sw)+4)
  s0=te-45;s1=te+45;seg=on[int(s0*FR):int(s1*FR)];nbt=len(seg)//int(BEAT*FR);worst=0
  if nbt>8:
    pb_=np.array([seg[k*int(BEAT*FR):(k+1)*int(BEAT*FR)].mean() for k in range(nbt)]);medb=np.median(pb_);lowb=pb_<0.3*medb;k=0
    while k<nbt:
      if lowb[k]:
        j=k
        while j<nbt and lowb[j]:j+=1
        worst=max(worst,j-k)
        if j-k>4:add('C1',s0+k*BEAT,s0+j*BEAT,(j-k)/4,f'groove collapses for {(j-k)/4:.1f} bars (onset density <30% of local median)')
        k=j
      else:k+=1
  r['c1_longest_low_bars']=round(worst/4,2)
  # events that fall inside the window (attribution)
  r['events_in_window']=sorted({e['check'] for e in ev if e['check'] not in('P1','test_global_grid_no_drift') and te-45<=e['t']<=te+60})
  rows.append(r)
res=dict(sid=a.sid,info=info,events=ev,entries=rows,n_entries=len(ENTRIES),hours=round(dur/3600,3))
json.dump(res,open(f'{a.out}/{a.sid}.json','w'),indent=1,default=float)
print(a.sid,'events',{k:sum(1 for e in ev if e['check']==k) for k in sorted({e['check'] for e in ev})},info)

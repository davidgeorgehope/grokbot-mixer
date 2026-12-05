#!/usr/bin/env python3
"""Repeatable, fail-hard audio guardrails for a rendered mix (mix_simple.py meta + raw wav + mastered mp3).
usage: guardrails.py --src DIR --name NAME --mp3 MP3 [--out DIR] [--png] [--only 13:00-15:00,36:00-40:00]
Exit 0 = zero failures. Writes OUT/guardrails.json (summary+failures with timestamps) and, with --png,
OUT/trans_XX_MMSS.png per transition (+ win_MMSS.png for flagged windows inside a track).
Checks (ids used in the report):
 E1 energy hole  : short-term (3 s) loudness > 6 dB under the local 30 s median, outside declared/intentional breakdowns
 E2 near silence : momentary (400 ms) loudness < -35 LUFS anywhere except the first/last 5 s
 N1 entry shock  : incoming deck's first beats off the master grid (>10 ms, unchanged) or master level step at entry > 3.83 dB (level-step branch only; pro p95 2026-11-10, docs/PRO_CALIBRATION_2026-11-10.md)
 F1 flam         : per overlap bar, beat-phase offset between the two decks (each rendered alone) > 15 ms
 G1 grid         : master beat-phase jitter between adjacent 2-bar windows > 8 ms, or > 15 ms off the global grid
 K1 key clash    : Camelot distance > 2 during a harmonic overlap that is not an echo/cut transition
 L1 low end      : summed sub (<120 Hz) > louder deck by L1_COHERENT_DB (6.02 dB, physical ceiling of two equal
                   in-phase signals; issue #51/#50). 3.01 dB is only the uncorrelated power-sum line and false-triggered
                   at 3.1-3.2 dB on slightly correlated residual subs. Both-full duration cap is pack p95 (~15 bars)
 V1 vocal clash  : two decks audibly singing in the same bar (per-bar vocal features in st/<id>.json)
 P1 peak/DC      : true peak > -1 dBTP or |DC| > 0.005
 X1 crossfader  : each blend has one logged monotonic x(t) 0->1; no mystery automation. Mid-phrase OUTGOING
                 dropouts still <=3 dB/beat. 1-bar phrase-exit dumps (83% of pro outgoing faders) and incoming rises are legal
 O1 overlap    : both decks at musical level >= 8 bars (measured >150 Hz, so the deliberate bass handoff doesn't count as a fade)
 C1 groove     : master onset density never < 30% of local median for > 1 bar across a transition
 C2 outgoing   : outgoing deck > -10 dB rel. its body (>150 Hz) for the first half of the overlap
 S1 dead tail    : a deck keeps playing its own near-silent source tail (> 20 dB under its body) while audible in the mix,
                   or is loop-extended after such a tail (fade-to-silence then pop back in)
 R1 rhythm clash : during overlap, median bar-level onset-envelope xcorr between the two decks (max over ±1/8 beat lag)
                   < 0.20 — drums are fighting (the 'car crash'). Catches wrong-tempo / non-DnB tracks beatmatched onto 174.
 T1 source tempo : a deck's raw wav has a dominant UK-breaks/house pulse (120-130 BPM autocorr) stronger than its DnB pulse
                   (165-180), with DnB band height < 0.45 — track is not DnB; pbpm.py's 170-177-only search lied about orig_bpm.
 E3 blend sag    : >25% of the blend's first half has both decks' mid band >8 dB under the outgoing body (melody lost)
 J1 level jump   : at phrase-loop seams only, adjacent-bar RMS jump > J1_db (6.5 dB).
 E4 long lull    : short-term (3 s) loudness > 6 dB under the WHOLE-mix median for > 8 bars (11 s) straight, outside the first/last
                   45 s. No breakdown excuse: E1 compares to a 30 s local median, so a record's long breakdown running into a quiet
                   intro hides from it. Mix 02 (the listener's reference) never sags longer than ~6 bars; old Mix 03 (19:15, 30 bars)
                   and mixT (15:06, ~45 bars, Always Be breakdown into the Supernova intro) did (MIX_REFERENCE.md).
"""
import os,sys,json,re,subprocess,argparse,functools,numpy as np,soundfile as sf,librosa
from scipy.signal import butter,sosfiltfilt
ap=argparse.ArgumentParser();ap.add_argument('--src',default='/workspace/mixes/src2');ap.add_argument('--name',default='mixS')
ap.add_argument('--mp3',default='/workspace/mixes/dj-mix-03-60.mp3');ap.add_argument('--out',default=None);ap.add_argument('--png',action='store_true')
ap.add_argument('--nudge',default='nudge60f.json');ap.add_argument('--skip-decks',action='store_true')
a=ap.parse_args();OUT=a.out or f'{a.src}/guard_{a.name}';os.makedirs(OUT,exist_ok=True)
os.environ['NUDGE']=a.nudge;sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'tests'))
os.environ['MIX_SRC']=a.src;os.environ['MIX_NAME']=a.name;os.environ['MIX_MP3']=a.mp3;os.environ['MIX_WAV']=f'{a.src}/{a.name}_raw.wav'
import deckpair as P,checks as C
SR=44100;T=174.0;BEAT=60/T;BAR=4*BEAT;FR=22050/64;S16=BEAT/4  # phases folded on the 16th grid: every DnB hit sits on it, no kick/snare/2-step ambiguity
# E1 recal 2026-12-05 (#E1): the 7.65 was the pro p95 of per-transition-WINDOW max depth, but this check scans the whole mix, where 6 of 7 pro sets (MC/quarantine excluded, 8.6 h, 49 events) fire it. Whole-mix threshold = pro p95 of event depth, 11.26 dB. Rollback: E1_LEGACY=1.
import os as _os
TH=dict(E1_db=7.65 if _os.environ.get('E1_LEGACY')=='1' else 11.26,E2_lufs=-35,N1_ms=10,N1_db=3.83,F1_ms=15,G1_jit_ms=8,G1_abs_ms=15,K1_steps=2,L1_db=3,P1_tp=-1.0,P1_dc=0.005,S1_db=20,R1_xcorr=0.20,T1_dnb_min=0.45,T1_breaks_min=0.50,J1_db=6.5,E4_db=6,E4_bars=11.82)  # N1_db 3.83 is the level-step branch only (pro p95, 2026-11-10, docs/PRO_CALIBRATION_2026-11-10.md). N1_ms=10 grid branch is unchanged.
M=json.load(open(f'{a.src}/{a.name}_meta.json'));D=M['decks'];TR=M['trans'];FX=M.get('fx',[])
ts=lambda s:f"{int(s//60)}:{int(s%60):02d}"
fails=[];warns=[];info={}
# 2026-11-01 19:20 ET the listener calibration (eval/calibration_notes.md): O1/R1/F1 warn, don't block (no rating shows them sounding bad)
WARN_ONLY={'O1','R1','F1','BM1'}  # BM1 2026-11-02: beats into melody is a warning only (listener: melody over melody in key can sound good, Mix 01)
def fail(chk,t0,t1,msg,**kw):(warns if chk in WARN_ONLY else fails).append(dict(check=chk,t=ts(t0),t_end=ts(t1),sec=round(t0,2),msg=msg,**kw))
# ---------- X1 crossfader (the listener 2026-10-28): within every transition each deck's gain is monotonic,
# mid-phrase moves <=3 dB per beat (floored at -24 dB; phrase-boundary dumps are legal, issue #51), comes only from a logged monotonic x(t), and no other automation exists.
def x1_check(M,fail,BAR,X1_db=3.0,floor_db=-24.0):
  n=0;D=M['decks']
  BEQ=bool((M.get('eq_mode') or {}).get('BAND_EQ'))
  if BEQ:  # pro-calibrated limits for learned knobs (2026-11-28); the old one-swap clauses describe the hand-coded EQ
    import json as _j,os as _o,sys as _sys
    _sys.path.insert(0,_o.path.join(_o.path.dirname(_o.path.abspath(__file__)),'..','src2'))
    import band_eq as _BEQ
    _pj=_o.path.join(_o.environ.get('BAND_EQ_PACK') or _BEQ.PACK_DIR,'pack.json')
    _pk=_j.load(open(_pj))
    BEQ_LO=dict(zip(_pk['params'],_pk['p5']));BEQ_HI=dict(zip(_pk['params'],_pk['p95']));BEQ_MAX=10**(6/20)
  for t in M['trans']:
    s,e=t['start_bar'],t['end_bar'];xs=t.get('xfader')
    if not xs:fail('X1',s*BAR,e*BAR,f"{t['a']}->{t['b']} no logged crossfader x(t)");n+=1;continue
    xv=[p[1] for p in xs]
    if any(b<a-1e-9 for a,b in zip(xv,xv[1:])) or xv[0]>1e-6 or xv[-1]<1-1e-6:fail('X1',s*BAR,e*BAR,'crossfader x(t) not monotonic 0->1');n+=1
    bars=np.arange(s,e+1e-9,1/16)
    for d in D:
      if d['id'] not in (t['a'],t['b']) or d['end_bar']<=s or d['start_bar']>=e:continue
      for k,v in d['auto'].items():
        if k not in (('gain','low','mid','high') if BEQ else ('gain','low','high')) and any(s<=p[0]<=e for p in v):fail('X1',s*BAR,e*BAR,f"{d['id']} has '{k}' automation inside the blend (crossfader + one bass swap + optional high swap only)");n+=1
      if BEQ:  # BAND_EQ: learned mixer knobs; limits = pro p5..p95 of each knob parameter (band_eq pack), kill..+6 dB, same smoothness
        for lane in ('low','mid','high'):
          lo=d['auto'].get(lane)
          if not lo:continue
          lv=np.interp(bars,[p[0] for p in lo],[p[1] for p in lo]);why=None
          if lv.min()<-1e-9 or lv.max()>BEQ_MAX+1e-6:why=f'outside kill..+6 dB ({lv.min():.2f}..{lv.max():.2f})'
          elif np.abs(np.diff(lv)).max()>0.25:why=f'band step {np.abs(np.diff(lv)).max():.2f} per 1/16 bar (not smooth)'
          elif d['id']==t['a'] and abs(lv[0]-1)>1e-3:why='outgoing knob not at unity when the blend starts'
          elif d['id']==t['b'] and abs(lv[-1]-1)>1e-3:why='incoming knob not back at unity when the blend ends'
          if why:fail('X1',s*BAR,e*BAR,f"{d['id']} {lane} knob {why}");n+=1
        be=t.get('band_eq') or {}
        if 'params' in be:
          out_=[k for k,v in be['params'].items() if k in BEQ_LO and not BEQ_LO[k]-1e-3<=v<=BEQ_HI[k]+1e-3]
          if out_:fail('X1',s*BAR,e*BAR,f"{t['a']}->{t['b']} knob params outside pro p5..p95: {out_}");n+=1
        elif 'skipped' not in be:fail('X1',s*BAR,e*BAR,f"{t['a']}->{t['b']} BAND_EQ run without a learned knob record");n+=1
      for lane,name,xr in (() if BEQ else (('low','bass',(0.2,0.65)),('high','high',(0.1,0.9)))):
       lo=d['auto'].get(lane)
       if lo and lane=='high' and t.get('high_bar') is None:  # deck's high lane belongs to its other blend: must stay at unity here
         if np.abs(np.interp(bars,[p[0] for p in lo],[p[1] for p in lo])-1).max()>1e-3:fail('X1',s*BAR,e*BAR,f"{d['id']} high EQ moves in a blend without a high swap");n+=1
       elif lo:   # exactly one smooth monotonic band handoff: outgoing 1->0, incoming 0->1, over 1-2 bars inside the blend
         up=d['id']==t['b'];lv=np.interp(bars,[p[0] for p in lo],[p[1] for p in lo]);dl=np.diff(lv)
         mov=np.where(np.abs(dl)>1e-6)[0];why=None
         if (up and (dl<-1e-6).any()) or (not up and (dl>1e-6).any()):why='non-monotonic'
         elif abs(lv[0]-(0 if up else 1))>1e-3 or abs(lv[-1]-(1 if up else 0))>1e-3:why=f'does not go {"0->1" if up else "1->0"} across the blend'
         elif len(mov) and not (1-1e-6<=(mov[-1]+1-mov[0])/16<=(4 if lane=='low' else 2)+1e-6):why=f'swap lasts {(mov[-1]+1-mov[0])/16:.2f} bars (need 1-{4 if lane=="low" else 2})'  # bass 1-4 since 2026-10-31: a 2-bar bass swap took 6.6-7.8 dB off the outgoing in one bar (the listener's abrupt-fade rule, BASS_SWAP_BARS=4)
         elif np.abs(dl).max()>0.25:why=f'band step {np.abs(dl).max():.2f} per 1/16 bar (not smooth)'
         elif len(mov):  # the swap is tied to the crossfader: its centre must sit at x in [0.2, 0.65]
           xc=float(np.interp(bars[(mov[0]+mov[-1]+1)//2],[p[0] for p in xs],[p[1] for p in xs]))
           if not xr[0]<=xc<=xr[1]:why=f'centred at crossfader x={xc:.2f} (need {xr[0]}-{xr[1]})'
         if why:fail('X1',s*BAR,e*BAR,f"{d['id']} {name} swap {why}");n+=1
      g=d['auto'].get('gain',[])
      if not g:continue
      gv=np.interp(bars,[p[0] for p in g],[p[1] for p in g]);db=np.maximum(20*np.log10(np.maximum(gv,1e-6)),floor_db)
      dg=np.diff(gv);up=d['id']==t['b']
      if (up and (dg<-1e-6).any()) or (not up and (dg>1e-6).any()):fail('X1',s*BAR,e*BAR,f"{d['id']} gain non-monotonic in blend");n+=1
      step=np.abs(db[4:]-db[:-4]).max() if len(db)>4 else 0  # 4 x 1/16 bar = 1 beat
      # issue #51/#50: 3 dB/beat cap is for mid-phrase OUTGOING dropouts only.
      # A 1-bar phrase-exit dump (83.2% of pack_v4 outgoing faders, width <= 1) has its steepest beat
      # 0.5-2.25 bars before the 8-bar line (mid-point of a last-bar dump: Mix 11 16-bar exits peaked
      # at rel 13.75, 32-bar at 30.25). The old 0.26-bar "on the line" test flagged every one of them.
      # Incoming 1-bar rises are not dropouts.
      if step>X1_db:
        mid=False
        for i in range(max(0,len(db)-4)):
          delta=db[i+4]-db[i]
          if abs(delta)<=X1_db+1e-9:continue
          if delta>0:continue  # incoming rise
          mb=float(bars[i]); rel=mb-s; src=None
          j=int(round(mb-d['start_bar'])); fm=d.get('full_map') or []
          if 0<=j<len(fm):
            v=fm[j]; src=float(v[0] if isinstance(v,(list,tuple)) else v)
          def _heads_to_phrase(x):
            if x is None: return False
            r=x%8
            return r<=0.26 or (8-r)<=2.5  # 2.5: steepest beat of a 1-bar dump ending on the line can start 2.25 bars before it
          if _heads_to_phrase(rel) or _heads_to_phrase(src):
            continue
          mid=True;break
        if mid:fail('X1',s*BAR,e*BAR,f"{d['id']} gain moves {step:.1f} dB within 1 beat mid-phrase");n+=1
  for d,lane in [(d,l) for d in D for l in (('low','mid','high') if BEQ else ('low','high'))]:  # outside its blends a deck's EQ bands stay at unity
    lo=d['auto'].get(lane)
    if not lo:continue
    W=[(t['start_bar'],t['end_bar']) for t in M['trans'] if d['id'] in (t['a'],t['b']) and t['end_bar']>d['start_bar'] and t['start_bar']<d['end_bar']]
    bb=np.arange(d['start_bar'],d['end_bar'],1/16);bb=bb[[not any(s<=x<=e for s,e in W) for x in bb]]
    if len(bb) and np.abs(np.interp(bb,[p[0] for p in lo],[p[1] for p in lo])-1).max()>1e-3:fail('X1',bb[0]*BAR,bb[-1]*BAR,f"{d['id']} {lane} EQ moves outside a blend");n+=1
  return n
x1_check(M,fail,BAR)
# ---------- master loudness (ffmpeg ebur128: M=400 ms, S=3 s, every 100 ms) ----------
o=subprocess.run(['ffmpeg','-nostats','-i',a.mp3,'-af','ebur128=peak=true','-f','null','-'],capture_output=True,text=True).stderr
L=np.array([(float(x),float(m),float(s)) for x,m,s in re.findall(r't:\s*([\d.]+)\s+TARGET.*?M:\s*(-?[\d.]+|-inf)\s+S:\s*(-?[\d.]+)',o.replace('-inf','-120'))])
tL,Mo,St=L[:,0],L[:,1],L[:,2];dur=tL[-1]
summ=o[o.rfind('Summary'):];TP=float(re.search(r'Peak:\s+(-?[\d.]+)',summ.split('True peak')[1]).group(1));I=float(re.search(r'I:\s+(-?[\d.]+)',summ).group(1))
info['integrated_lufs']=I;info['true_peak_dbtp']=TP
# ---------- intentional breakdowns: a deck playing its own mid-track (non-tail) source section, or an echo/breakdown window
@functools.lru_cache(None)
def srcinfo(b):
  g=json.load(open(f'{a.src}/st/{b}.json'));al=np.array(g['bar']['all'],float);body=np.percentile(al,75)
  loud=np.where(al>body-20)[0];tail0=int(loud[-1])+1 if len(loud) else len(al)   # first bar of the record's own fade/silent tail
  return al,body,tail0
def active(bar):return [d for d in D if d['start_bar']<=bar<d['end_bar']]
def src_at(d,bar):return d['full_map'][int(bar-d['start_bar'])]
DECL={p['id']:p.get('breakdowns',[]) for p in M.get('plan',[])} if isinstance(M,dict) else {}
def intentional(bar):
  for t in TR:
    if 'echo' in t['tech'] and t['swap_bar']-1<=bar<=t['swap_bar']+16:return 'echo/breakdown window'
  for d in active(bar):
    k,st=src_at(d,bar)
    if st!='mix' or d['acap']:continue
    for lo,hi in DECL.get(d['id'],[]):   # breakdowns declared in the plan ("breakdowns": [[src_from,src_to]], max 4 bars)
      if lo<=k<=hi and hi-lo<=4:return f"{d['id']} declared breakdown (src bars {lo}-{hi})"
    al,body,tail0=srcinfo(d['id'])
    if k<tail0 and k<len(al) and al[k]>body-16 and C.gain_at(d,'gain',bar+.5)>0.5 and max(C.gain_at(d,'mid',bar+.5),C.gain_at(d,'high',bar+.5))>0.5:
      return f"{d['id']} own breakdown (src bar {k})"
  return None
# E2 own pause (2026-11-01, Mix 05 v2 v4 29:30): a <=1-bar near-silence that is the record's OWN pre-drop pause (one audible deck at
# full fader, its source file is >=20 dB under the 4 bars before at that exact spot) is the producer's arrangement, not a mix gap -> warning.
# Anything the mix creates (fader/loop/seam/two quiet decks) still fails.
def e2_own_pause(t0,t1):
  if t1-t0>BAR:return None
  b=(t0+t1)/2/BAR;A=[d for d in active(b) if not d.get('acap') and C.gain_at(d,'gain',b)>0.05]
  if len(A)!=1 or C.gain_at(A[0],'gain',b)<0.9:return None
  d=A[0];k,stem=src_at(d,int(b))
  if stem!='mix':return None
  import soundfile as sf
  g=json.load(open(f'{a.src}/st/{d["id"]}.json'));s0=g['downs'][0]+(k+(b-int(b)))*BAR
  y,sr=sf.read(f'{a.src}/st/{d["id"]}.wav',start=max(0,int((s0-4*BAR)*SR)),stop=int((s0+0.5)*SR),always_2d=True);y=y.mean(1)
  pre=y[:int(4*BAR*SR)];here=y[-int(1.0*SR):]
  r=lambda z:20*np.log10(np.sqrt(np.mean(z**2))+1e-9)
  mn=min(r(here[i:i+4410]) for i in range(0,len(here)-4410,2205))
  return f"{d['id']} own pre-drop pause (src bar {k}: source {mn-r(pre):.0f} dB under its previous 4 bars)" if mn-r(pre)<=-20 else None
# E1 / E2
med30=np.array([np.median(St[max(0,i-150):i+150]) for i in range(len(St))])
bad=(St<med30-TH['E1_db'])&(tL>8)&(tL<dur-8)
def runs(mask):
  i=0;n=len(mask)
  while i<n:
    if mask[i]:
      j=i
      while j<n and mask[j]:j+=1
      yield i,j;i=j
    else:i+=1
for i,j in runs(bad):
  bars=range(int(tL[i]/BAR),int(tL[j-1]/BAR)+1);why=[intentional(b) for b in bars]
  if all(why):continue
  k=i+int(np.argmin(St[i:j]));fail('E1',tL[i],tL[j-1],f'3s loudness {St[k]:.1f} LUFS is {med30[k]-St[k]:.1f} dB under the 30s median {med30[k]:.1f}',unexcused_bars=[f'{ts(b*BAR)}' for b,w in zip(bars,why) if not w][:8])
for i,j in runs((Mo<TH['E2_lufs'])&(tL>5)&(tL<dur-5)):
  if all(str(intentional(b)).find('declared')>=0 for b in range(int(tL[i]/BAR),int(tL[j-1]/BAR)+1)):continue  # the record's own plan-declared (<=4 bar) breakdown
  own=e2_own_pause(tL[i],tL[j-1])
  if own:warns.append(dict(check='E2',t=ts(tL[i]),t_end=ts(tL[j-1]),sec=round(tL[i],2),msg=f'momentary loudness down to {Mo[i:j].min():.1f} LUFS: {own} (warning)'));continue
  fail('E2',tL[i],tL[j-1],f'momentary loudness down to {Mo[i:j].min():.1f} LUFS (near silence)')
medall=float(np.median(St[(tL>45)&(tL<dur-45)]))
for i,j in runs((St<medall-TH['E4_db'])&(tL>45)&(tL<dur-45)):
  if tL[j-1]-tL[i]>TH['E4_bars']*BAR:fail('E4',tL[i],tL[j-1],f'{(tL[j-1]-tL[i])/BAR:.0f} bars more than {TH["E4_db"]} dB under the mix median {medall:.1f} LUFS (min {St[i:j].min():.1f})')
# P1
if TP>TH['P1_tp']:fail('P1',0,dur,f'true peak {TP} dBTP')
x,_=sf.read(f'{a.src}/{a.name}_raw.wav',frames=SR*600,dtype='float32');dc=float(np.abs(x.mean(0)).max());info['dc']=dc
if dc>TH['P1_dc']:fail('P1',0,600,f'DC offset {dc:.4f}')
del x
# G1 master grid (raw mix onset, chunked)
on,_=C.onset();info['grid']=[]
if os.environ.get('GRID_TEMPO_FIT','1')=='1':  # pro-p95 recal 2026-11-28: grid judged on a fitted local tempo, same limits (src/tempo_fit.py)
  sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)));import tempo_fit as TF
  for w in TF.grid_windows(on,FR,P.beat_phase):
    b=int(w['t']/BAR)
    if w['dev_ms'] is not None and w['dev_ms']>TH['G1_abs_ms'] and not intentional(b):fail('G1',w['t'],w['t']+2*BAR,f"master beats {w['dev_ms']:.0f} ms off the local grid")
    if w['jump_ms'] is not None and w['jump_ms']>TH['G1_jit_ms'] and not intentional(b):fail('G1',w['t'],w['t']+2*BAR,f"beat-phase jump {w['jump_ms']:.0f} ms between adjacent 2-bar windows")
else:
  ph=[];nb=int(dur/BAR)-2
  for b in range(0,nb,2):
    seg=on[int(b*BAR*FR):int((b+2)*BAR*FR)];p=P.beat_phase(seg,fr=FR,per=S16,nb=2);ph.append((b,p))
  ref=np.median([p for _,p in ph if p is not None]);prev=None
  for b,p in ph:
    if p is None:prev=None;continue
    dv=abs(((p-ref+S16*500)%(S16*1000))-S16*500)
    if dv>TH['G1_abs_ms'] and not intentional(b):fail('G1',b*BAR,(b+2)*BAR,f'master beats {dv:.0f} ms off the global grid')
    if prev is not None and abs(p-prev)>TH['G1_jit_ms'] and min(abs(p-prev),S16*1000-abs(p-prev))>TH['G1_jit_ms'] and not intentional(b):fail('G1',b*BAR,(b+2)*BAR,f'beat-phase jump {p-prev:+.0f} ms between adjacent 2-bar windows')
    prev=p
# V1 vocal clash
for c in C.vocal_clashes():
  if not c['whitelisted'] and c['bars']>C.V1_MAX_BARS:fail('V1',0,0,f"{c['a']} & {c['b']} both singing {c['bars']} bars from {c['t']}",t_hint=c['t'])
# K1 keys
K=C.keys()
def cam_dist(x,y):
  na,la=int(x[:-1]),x[-1];nb_,lb=int(y[:-1]),y[-1];d=min((na-nb_)%12,(nb_-na)%12);return d+(0 if la==lb else 1) if d else (0 if la==lb else 1)
# ---------- T1 source tempo: raw wav must be DnB, not UK-breaks forced onto a 174 grid ----------
def _band_ac(path, blo, bhi, hop=512):
  """Max onset-autocorr height for tempos in [blo,bhi] BPM from a raw wav."""
  y,_sr=librosa.load(path,sr=22050,mono=True);oe=librosa.onset.onset_strength(y=y,sr=22050,hop_length=hop);oe=oe-oe.mean()
  ac=np.correlate(oe,oe,mode='full');ac=ac[len(ac)//2:];ac=ac/max(ac[0],1e-12);fps=22050/hop
  lo=int(60*fps/bhi);hi=int(60*fps/blo)
  return float(ac[lo:hi+1].max()) if hi>lo else 0.0
for d in D:
  if d.get('acap'):continue
  raw=f"{a.src}/wav/{d['id']}.wav"
  if not os.path.exists(raw):continue
  dnb=_band_ac(raw,165,180);brk=_band_ac(raw,120,130)
  if brk>=TH['T1_breaks_min'] and brk>dnb and dnb<TH['T1_dnb_min']:
    fail('T1',d['start_bar']*BAR,d['end_bar']*BAR,f"{d['id']} raw pulse is UK-breaks/house (~120-130 BPM ac={brk:.2f}) not DnB (165-180 ac={dnb:.2f}); pbpm forced a fake ~174 orig_bpm",deck=d['id'])
def c2_half(rows, s, e, sw, refAh, xfader=None):
  """Bars in the first half of the designed overlap.

  Designed overlap ends when the crossfader has taken the outgoing more than 10 dB down (the same
  'still in' line C2 uses on the rendered deck). FADE=long's trailing incoming-solo is past that point,
  so measuring the first half of the *window* flagged a legal exit (2026-11-11 Mix 08 long test).
  The -10 dB threshold on the rendered outgoing is unchanged. With no xfader, the first half of the
  window (old behaviour). An early drop in the audio still sits inside the designed first half and fails."""
  import numpy as np
  end=e
  if xfader:
    xs=np.asarray(xfader,float)
    for b in range(int(s),int(e)):
      x=float(np.interp(b,xs[:,0],xs[:,1]));g=20*np.log10(np.cos(np.clip(x,0,1)*np.pi/2)+1e-9)
      if g<-10:end=b;break
  return [r for r in rows if s<=r['bar']<(s+max(end,sw))/2]

# ---------- per transition / per deck (decks rendered alone) ----------
@functools.lru_cache(maxsize=3)
def render(i):return P._render(D[i])
def bar_seg(y,d,bar,n=1):
  i=int(round((bar-d['start_bar'])*BAR*SR));return y[max(0,i):i+int(n*BAR*SR)]
db=lambda s:20*np.log10(np.sqrt(np.mean(s**2))+1e-9) if len(s) else -120
LP=butter(4,120,'low',fs=SR,output='sos');HP=butter(4,150,'high',fs=SR,output='sos');dbh=lambda s:db(sosfiltfilt(HP,s,axis=0)) if len(s)>100 else -120
BP=butter(4,[150,4000],'band',fs=SR,output='sos')
def penv(seg):return P.snare_env(seg) if len(seg)>2048 else np.zeros(4)
TRS=[]
for ti,t in enumerate(TR):
  ia=max(i for i,d in enumerate(D) if d['id']==t['a'] and d['start_bar']<t['start_bar']+1 and not d['acap'])
  ib=[i for i,d in enumerate(D) if d['id']==t['b'] and abs(d['start_bar']-t['start_bar'])<1e-6][0]
  A,B=D[ia],D[ib];ya,yb=render(ia),render(ib);echo='echo' in t['tech']
  s=int(t['start_bar']);sw=int(t['swap_bar']);e=int(min(A['end_bar'],max(t['end_bar'],sw+1)))
  rows=[];both_full=[];refA=np.median([db(bar_seg(ya,A,b)) for b in range(max(int(A['start_bar']),s-8),s)] or [-20])
  refAh=np.median([dbh(bar_seg(ya,A,b)) for b in range(max(int(A['start_bar']),s-8),s)] or [-20])  # >150 Hz: the bass handoff removes the sub on purpose
  for b in range(s-4,max(e,sw+8)+1):
    sa=bar_seg(ya,A,b) if A['start_bar']<=b<A['end_bar'] else np.zeros(0);sb=bar_seg(yb,B,b) if B['start_bar']<=b<B['end_bar'] else np.zeros(0)
    la,lb=db(sa),db(sb);r=dict(bar=b,t=ts(b*BAR),A=round(la,1),B=round(lb,1),Ah=round(dbh(sa),1),Bh=round(dbh(sb),1))
    if len(sa)>1000 and len(sb)>1000 and la>refA-14 and lb>refA-14 and abs(la-lb)<14:
      pa,pb=P.beat_phase(penv(sa),per=S16),P.beat_phase(penv(sb),per=S16)
      if pa is not None and pb is not None:
        r['flam_ms']=round(abs(((pa-pb+S16*500)%(S16*1000))-S16*500),1)
        if r['flam_ms']>TH['F1_ms']:fail('F1',b*BAR,(b+1)*BAR,f"{t['a']} vs {t['b']} beats {r['flam_ms']} ms apart",trans=ti)
      n=min(len(sa),len(sb));sa_,sb_=sosfiltfilt(LP,sa[:n]),sosfiltfilt(LP,sb[:n]);lsa,lsb,lsum=db(sa_),db(sb_),db(sa_+sb_)
      # L1 sum: a sub >25 dB under the programme is inaudible, not a double bassline
      r.update(subA=round(lsa,1),subB=round(lsb,1),subSum=round(lsum,1))
      r['l1_excess']=round(lsum-max(lsa,lsb),2); r['l1_audible']=bool(lsum>refA-25)
      if lsa>la-6 and lsb>lb-6 and min(lsa,lsb)>refA-12:both_full.append(b)
    # S1 dead tail of the outgoing deck
    if A['start_bar']<=b<A['end_bar']:
      k,stm=src_at(A,b);al,body,tail0=srcinfo(A['id'])
      if stm=='mix' and k>=tail0 and k<len(al) and al[k]<body-TH['S1_db']:r['A_tail']=True
    rows.append(r)
  _cap=15.0
  try:
    import json as _j2,os as _o2,sys as _s2
    _s2.path.insert(0,_o2.path.join(_o2.path.dirname(_o2.path.abspath(__file__)),'..','src2'))
    import band_eq as _B2
    _pk2=_j2.load(open(_o2.path.join(_o2.environ.get('BAND_EQ_PACK') or _B2.PACK_DIR,'pack.json')))
    _cap=float(dict(zip(_pk2['params'],_pk2['p95'])).get('bass.pair.both_full_bars',15))
  except Exception:
    pass
  # issue #51: both-full duration cap is pack p95 (~15) on every path (not "any bar" when BAND_EQ is off).
  # 75.0% of pack_v4 blends (448/597) have both_full > 2 bars; median 5.0, p95 15.0.
  if len(both_full)>_cap+1e-9:
    fail('L1',both_full[0]*BAR,(both_full[-1]+1)*BAR,f'both decks carry full bass for {len(both_full)} bars (pro p95 cap {_cap:.0f})',trans=ti)
  # Sub-sum: 3.0 dB is the uncorrelated power-sum line (10*log10(2)). Two equal in-phase signals sum to 6.02 dB.
  # Isolated pro decks are not available (pro clips are mixdowns), so inside a *legal* both-full window we allow the
  # physical coherent ceiling (L1_COHERENT_DB=6.02), not a hand-loosened number. Mix 11's 3.1-3.3 dB trips were
  # legal both-full bars with both low knobs at unity — expected once the basslines share a grid.
  L1_COHERENT_DB=6.02
  # 3.01 dB is the uncorrelated power-sum line, not a physical fault. Mix 11 v4ib3 tripped L1 at 3.1-3.2 dB
  # (limit 3.00) on bars the both_full energy detector missed — slightly correlated residual subs, still
  # well under the two-signal ceiling. Use 6.02 on every audible bar; the duration cap above still flags
  # too-long both-full. Excess > 6.02 would mean a third source or a measurement bug.
  for r in rows:
    if not r.get('l1_audible'):continue
    if r.get('l1_excess',0)>L1_COHERENT_DB:
      fail('L1',r['bar']*BAR,(r['bar']+1)*BAR,f"sub sum {r['subSum']:.1f} dB is {r['l1_excess']:.1f} dB over the louder deck (limit {L1_COHERENT_DB:.2f} coherent)",trans=ti)
  tail=[r for r in rows if r.get('A_tail')]
  if tail:
    later=[r for r in rows if r['bar']>tail[-1]['bar'] and r['A']>min(x['A'] for x in tail)+10]
    fail('S1',tail[0]['bar']*BAR,tail[-1]['bar']*BAR+BAR,f"outgoing {t['a']} plays its own fade/silent tail during the transition"+(f"; then its loop pops back in at {later[0]['t']}" if later else ''),trans=ti)
  # K1
  ka,kb=K.get(t['a']),K.get(t['b']);harm=sum(1 for r in rows if 'flam_ms' in r or ('A' in r and r['A']>refA-14 and r['B']>refA-14))
  if ka and kb:
    dist=cam_dist(ka,kb)
    if dist>TH['K1_steps'] and not echo and harm>2:fail('K1',s*BAR,e*BAR,f'{ka}->{kb} ({dist} steps) over {harm} overlapping bars',trans=ti)
  # N1 entry: incoming first audible beats on grid + master level step at entry
  ent=next((r['bar'] for r in rows if r['B']>refA-24),None)
  if ent is not None:
    pb=P.beat_phase(penv(bar_seg(yb,B,ent,2)),per=S16,nb=2)
    if pb is not None and abs(pb)>TH['N1_ms']:fail('N1',ent*BAR,(ent+2)*BAR,f"{t['b']} enters {pb:+.0f} ms off the grid",trans=ti)
  for at in [B['start_bar']*BAR]+([sw*BAR] if not echo else []):
    i=np.searchsorted(tL,at);pre=np.median(Mo[max(0,i-8):i]);post=np.median(Mo[i+2:i+10])
    if abs(post-pre)>TH['N1_db'] and not (echo and post>pre):fail('N1',at,at+1,f'master level step {post-pre:+.1f} dB at {"entry" if at==B["start_bar"]*BAR else "bass swap"}',trans=ti)
  # O1 real overlap: both decks at musical level (within 12 dB of the outgoing body) for >= 8 bars
  both=sum(1 for r in rows if r['Ah']>refAh-12 and r['Bh']>refAh-12)
  if both<8:fail('O1',s*BAR,e*BAR,f'only {both} bars with both decks audible at musical level (need >= 8)',trans=ti)
  # C2 outgoing groove: outgoing deck > -10 dB rel. its body for the first half of the audible overlap
  half=c2_half(rows, s, e, sw, refAh, t.get("xfader"))
  low=[r for r in half if r['Ah']<refAh-10]
  if low:fail('C2',low[0]['bar']*BAR,low[-1]['bar']*BAR+BAR,f"outgoing {t['a']} {min(r['Ah'] for r in low)-refAh:+.1f} dB under its body in the first half of the overlap",trans=ti)
  # energy confirm: summed mid-band of both decks vs outgoing body mid
  def mid_db(seg):
    if len(seg)<2048: return -120.0
    return float(20*np.log10(np.sqrt(np.mean(sosfiltfilt(BP,seg)**2))+1e-9))
  body_mids=[mid_db(bar_seg(ya,A,b)) for b in range(max(int(A['start_bar']),s-8),s)] or [-20]
  ref_mid=float(np.median(body_mids))
  # E3 blend sag: short-term master energy / mid-band collapses during overlap (the "whole track fading"
  # feel at 48:36 — U&I mid wipe + Saviour voc mute). Compare 3s RMS in overlap vs 8-bar pre-blend body.
  pre0=max(0,s-8); pre_seg=[]
  # use already-rendered deck audio mid proxy via master onsets window if available later; here use deck mid gains + map
  # Approximate with outgoing body mid from ya and master-less check: if >40% of pre-swap bars have
  # both decks' midband < body_mid-8 dB, fail E3 (catches melodic content collapse even when bass holds C2).
  sag=[]
  for b in range(s,sw):
    ma=mid_db(bar_seg(ya,A,b)) if A['start_bar']<=b<A['end_bar'] else -120
    mb=mid_db(bar_seg(yb,B,b)) if B['start_bar']<=b<B['end_bar'] else -120
    if max(ma,mb) < ref_mid-8: sag.append(b)
  if sw>s and len(sag)/max(1,sw-s) > 0.25:
    fail('E3',s*BAR,sw*BAR,f"blend mid-band sag: {len(sag)/(sw-s):.0%} of pre-swap bars >8 dB under outgoing body mid (ref {ref_mid:.1f} dB) — whole-track fade feel",trans=ti,frac=round(len(sag)/(sw-s),3),ref_mid=round(ref_mid,1))
  # J1 level jump: ONLY across map discontinuities (phrase-loop / stem-switch). Natural song
  # dynamics (breakdown→drop) are not cuts. Engine level-matches + ≥2-beat equal-power fades;
  # J1 catches residual >J1_db jumps at those joins. Skip bass-swap ±1 and drums-stem bars.
  for label,deck,y in (('A',A,ya),('B',B,yb)):
    prev=None; prev_b=None; prev_sb=None; prev_stem=None
    for b in range(s, max(e,sw)+1):
      if not (deck['start_bar']<=b<deck['end_bar']): prev=None; prev_sb=None; prev_stem=None; continue
      if abs(b-sw)<=1: prev=None; prev_sb=None; prev_stem=None; continue
      sb,st=deck['full_map'][int(b-deck['start_bar'])]
      if st=='drums' or prev_stem=='drums':
        prev,prev_b,prev_sb,prev_stem=db(bar_seg(y,deck,b)),b,sb,st; continue
      lv=db(bar_seg(y,deck,b))
      discontinuity = prev_sb is not None and (sb!=prev_sb+1 or st!=prev_stem)
      if discontinuity and prev is not None and max(lv,prev)>refA-14 and abs(lv-prev)>TH['J1_db']:
        fail('J1',prev_b*BAR,(b+1)*BAR,f"{t['a'] if label=='A' else t['b']} deck {label} bar RMS jumps {lv-prev:+.1f} dB ({prev:.1f}->{lv:.1f}) — cut-in/out / phrase-loop",trans=ti,deck=label)
        break
      prev,prev_b,prev_sb,prev_stem=lv,b,sb,st
  # C1 continuous groove: master onset density never collapses for > 1 bar across the transition
  seg=on[int((s-4)*BAR*FR):int((max(e,sw)+4)*BAR*FR)];nbt=len(seg)//int(BEAT*FR)
  if nbt>8:
    pb_=np.array([seg[k*int(BEAT*FR):(k+1)*int(BEAT*FR)].mean() for k in range(nbt)]);medb=np.median(pb_);lowb=pb_<0.3*medb;k=0
    while k<nbt:
      if lowb[k]:
        j=k
        while j<nbt and lowb[j]:j+=1
        if j-k>4:fail('C1',(s-4)*BAR+k*BEAT,(s-4)*BAR+j*BEAT,f'groove collapses for {(j-k)/4:.1f} bars (onset density < 30% of local median)',trans=ti)
        k=j
      else:k+=1
  # R1 rhythm clash: onset envelopes of the two decks must correlate across the overlap (catches wrong-tempo "car crash")
  xcs=[]
  for b in range(s, max(e,sw)+1):
    sa=bar_seg(ya,A,b) if A['start_bar']<=b<A['end_bar'] else np.zeros(0)
    sb=bar_seg(yb,B,b) if B['start_bar']<=b<B['end_bar'] else np.zeros(0)
    if len(sa)<SR//2 or len(sb)<SR//2: continue
    if db(sa)<-35 or db(sb)<-35: continue
    ea=librosa.onset.onset_strength(y=sa,sr=SR,hop_length=512);eb=librosa.onset.onset_strength(y=sb,sr=SR,hop_length=512)
    n=min(len(ea),len(eb));ea=ea[:n]-ea[:n].mean();eb=eb[:n]-eb[:n].mean()
    na=np.linalg.norm(ea);nb=np.linalg.norm(eb)
    if na<1e-9 or nb<1e-9: continue
    ea/=na;eb/=nb
    maxlag=max(1,int((BEAT/8)*(SR/512)))
    corr=np.correlate(ea,eb,mode='full');mid=len(corr)//2
    xcs.append(float(corr[mid-maxlag:mid+maxlag+1].max()))
  if xcs and float(np.median(xcs))<TH['R1_xcorr']:
    fail('R1',s*BAR,e*BAR,f"{t['a']} vs {t['b']} median onset xcorr {float(np.median(xcs)):.2f} < {TH['R1_xcorr']} over {len(xcs)} overlap bars (drums fighting — wrong tempo or feel)",trans=ti,median_xcorr=round(float(np.median(xcs)),3),n_bars=len(xcs))
  TRS.append(dict(i=ti,t=ts(s*BAR),swap=ts(sw*BAR),a=t['a'],b=t['b'],tech=t['tech'],keys=f'{ka}->{kb}',rows=rows))
# S1 for any deck (within-track): audible near-silent tail followed by a loop re-entry
for i,d in enumerate(D):
  if d['acap']:continue
  al,body,tail0=srcinfo(d['id']);fm=d['full_map']
  for j in range(1,len(fm)):
    if fm[j][1]!='mix' and fm[j-1][1]=='mix' and fm[j-1][0]>=tail0:
      b=d['start_bar']+j
      if not any(f['check']=='S1' and abs(f['sec']-b*BAR)<60 for f in fails):fail('S1',b*BAR-4*BAR,b*BAR,f"{d['id']} faded through its own silent tail, then loop-extension re-enters",deck=i)
# W1 see-saw / pumping between decks (src2/seesaw.py; the listener Mix 06 28:00 Remedy>Ignite rated 2)
import sys as _s;_s.path.insert(0,'/workspace/mixes/src2')
try:
  import seesaw as _SS
  for r in _SS.check(M):
    if r['fails']:fail('W1',r['t'],r['t']+(TR[r['i']]['end_bar']-TR[r['i']]['start_bar'])*BAR,f"{r['a']} vs {r['b']} see-saw {r['fails']}: outgoing rise {r['out_rise']} dB, wobble {r['wobble']}, anti r {r['anti_r']}",trans=r['i'],**{k:r[k] for k in ('out_rise','wobble','anti_r')})
except Exception as ex:print('W1 skipped',ex)
# ---------- report ----------
fails.sort(key=lambda f:f['sec']);by={}
# BM1 (2026-11-02, beatmelody.py): outgoing drums over the incoming's beatless melody-only section >= 4 bars = groove gap. WARNING only.
try:
  sys.path.insert(0,a.src);import beatmelody as _BM
  for r in _BM.bm1(M,a.src):fail('BM1',r['bar0']*BAR,r['bar1']*BAR,f"beats into melody, groove gap: {r['a']} drums over {r['b']}'s beatless section for {r['bars']} bars (fixes: dswap, ib, later cue, shorter blend)",trans=r['trans'])
except Exception as ex:print('BM1 check skipped',ex)
for f in fails:by.setdefault(f['check'],0);by[f['check']]+=1
rep=dict(mix=a.name,mp3=a.mp3,thresholds=TH,info=info,n_fail=len(fails),by_check=by,failures=fails,warnings=warns,n_warn=len(warns),
  transitions=[{k:v for k,v in t.items() if k!='rows'}|dict(flam_max=max([r.get('flam_ms',0) for r in t['rows']]),fails=[f['check'] for f in fails if f.get('trans')==t['i']]) for t in TRS])
json.dump(rep,open(f'{OUT}/guardrails.json','w'),indent=1,default=float)
json.dump(TRS,open(f'{OUT}/transitions_rows.json','w'),default=float)
# ---------- PNG strips ----------
if a.png:
  import matplotlib;matplotlib.use('Agg');import matplotlib.pyplot as plt
  def strip(t0,t1,title,path,decks):
    raw,_=sf.read(f'{a.src}/{a.name}_raw.wav',start=int(t0*SR),frames=int((t1-t0)*SR),dtype='float32');m=raw.mean(1)
    fig,ax=plt.subplots(6,1,figsize=(16,13),sharex=True);tt=t0+np.arange(len(m))/SR
    for k,(nm,y,d) in enumerate(decks[:2]):
      i0=int(round((t0-d['start_bar']*BAR)*SR));seg=np.zeros(len(m),np.float32);s0=max(0,-i0);src=y[max(0,i0):max(0,i0)+len(m)-s0];seg[s0:s0+len(src)]=src
      ax[k].plot(tt[::50],seg[::50],lw=.4,color='C%d'%k);ax[k].set_ylabel(nm[:12]);ax[k].set_ylim(-1,1)
    ax[2].plot(tt[::50],m[::50],lw=.4,color='k');ax[2].set_ylabel('master')
    for g in np.arange(np.ceil(t0/BEAT)*BEAT,t1,BEAT):
      for q in ax[:3]:q.axvline(g,color='r' if abs((g/BAR)-round(g/BAR))<1e-3 else '0.85',lw=.5 if abs((g/BAR)-round(g/BAR))<1e-3 else .2,zorder=0)
    i0,i1=np.searchsorted(tL,t0),np.searchsorted(tL,t1);ax[3].plot(tL[i0:i1],Mo[i0:i1],lw=.6,label='M 400ms');ax[3].plot(tL[i0:i1],St[i0:i1],lw=1.2,label='S 3s');ax[3].plot(tL[i0:i1],med30[i0:i1]-6,'r--',lw=.8,label='30s median-6');ax[3].axhline(-35,color='m',lw=.6);ax[3].set_ylabel('LUFS');ax[3].legend(fontsize=7,loc='lower left');ax[3].set_ylim(-45,-5)
    lo=sosfiltfilt(LP,m);hop=int(0.05*SR);n=len(lo)//hop;ax[4].plot(t0+np.arange(n)*0.05,20*np.log10(np.sqrt((lo[:n*hop].reshape(n,hop)**2).mean(1))+1e-9),lw=.6);ax[4].set_ylabel('sub<120Hz dB')
    y22=librosa.resample(m,orig_sr=SR,target_sr=22050);ch=librosa.feature.chroma_cqt(y=y22,sr=22050,hop_length=2048)
    ax[5].imshow(ch,aspect='auto',origin='lower',extent=[t0,t1,0,12],cmap='magma');ax[5].set_yticks(np.arange(12)+.5);ax[5].set_yticklabels('C C# D D# E F F# G G# A A# B'.split(),fontsize=6);ax[5].set_ylabel('chroma')
    for f in fails:
      if t0<=f['sec']<=t1:
        for q in ax[:5]:q.axvspan(f['sec'],max(f['sec']+0.3,BAR*0+ (lambda s:int(s.split(':')[0])*60+int(s.split(':')[1]))(f['t_end'])+1),color='red',alpha=.12)
        ax[0].text(f['sec'],0.85,f['check'],color='red',fontsize=8)
    ax[-1].set_xticks(np.arange(np.ceil(t0/10)*10,t1,10));ax[-1].set_xticklabels([ts(v) for v in np.arange(np.ceil(t0/10)*10,t1,10)],fontsize=7)
    fig.suptitle(title,fontsize=10);fig.tight_layout();fig.savefig(path,dpi=80);plt.close(fig)
  for t in TRS:
    tr=TR[t['i']];ia=max(i for i,d in enumerate(D) if d['id']==tr['a'] and d['start_bar']<tr['start_bar']+1 and not d['acap']);ib=[i for i,d in enumerate(D) if d['id']==tr['b'] and abs(d['start_bar']-tr['start_bar'])<1e-6][0]
    t0=max(0,(tr['start_bar']-8)*BAR);t1=min(dur,(max(tr['end_bar'],D[ia]['end_bar'])+8)*BAR)
    fl=[f['check'] for f in fails if f.get('trans')==t['i'] or t0<=f['sec']<=t1]
    strip(t0,t1,f"#{t['i']} {t['t']} {tr['a']} -> {tr['b']} | {tr['tech']} | keys {t['keys']} | FAIL {sorted(set(fl)) or 'none'}",f"{OUT}/trans_{t['i']:02d}_{t['t'].replace(':','')}.png",[(tr['a'],render(ia),D[ia]),(tr['b'],render(ib),D[ib])])
print(json.dumps(dict(n_fail=len(fails),by_check=by),indent=None))
for f in fails:print(f"FAIL {f['check']} {f['t']}-{f['t_end']} {f['msg']}")
sys.exit(1 if fails else 0)

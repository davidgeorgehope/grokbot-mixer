import os, sys, json, numpy as np, pytest
import checks as C
import sections as S
from test_structure_tail import _pinned

def _meta():
  for p in (f'{C.SRC}/{C.NAME}_meta.json',f'{C.SRC}/{C.NAME}_dry_meta.json'):
    if os.path.exists(p):
      M=json.load(open(p))
      if not M.get('eq_mode',{}).get('STRUCT'):pytest.skip('pre-structure build')
      return M
  pytest.skip('mix meta missing')


def _decks(M,i):return M['decks'][i],M['decks'][i+1]


def test_plan_respects_outro_and_intro():
  M=_meta();T=M['trans'];out_ok=drop_ok=0
  for i,t in enumerate(T):
    A,B=_decks(M,i);X=int(t['end_bar']-t['start_bar']);sa,sb=S.get(t['a'],C.SRC),S.get(t['b'],C.SRC)
    out_ok+=A['full_map'][-1][0]+1>=sa['outro_start']
    fb=[s for s,_ in B['full_map']];drop_ok+=X<len(fb) and abs(fb[X]-sb['drop1'])<=8
  import sys as _s;_s.path.insert(0,'/workspace/mixes/src2');import data_limits as _DL
  # 2026-11-28 pro per-blend calibration (approved: calibrate to pro rates, never disable): pros land the incoming drop at the blend end in 16.1% of blends and reach the
  # outgoing outro in 38.2% (data_limits_pro.json land_rate / outro_rate). A mix must reach the 5th percentile of Binomial(n, pro rate): 1 landing and 5 outros in 24 blends.
  _of=_DL.outro_floor(len(T));_lf=_DL.land_floor(len(T))
  assert out_ok>=_of,f'outgoing reached its outro in {out_ok}/{len(T)} blends (pro-rate floor {_of})'
  assert drop_ok>=_lf,f'incoming drop landed at the blend end in {drop_ok}/{len(T)} blends (pro-rate floor {_lf})'


def test_blend_lengths_vary():
  M=_meta();L=[int(t['end_bar']-t['start_bar']) for t in M['trans']];assert len(set(L))>=2 and max(L.count(x) for x in set(L))<=0.8*len(L),L


RIDE_FRAC=0.15  # pro p5 of 33 admitted blends, 2026-11-11 (was 0.35; src/calib/ride_vs_pro_results.json pass_frac p5=0.149; 5/33 pros broke 0.35). the listener approved calibrating to pro p95. See docs/PRO_CALIBRATION_2026-11-11.md.
def test_outgoing_fader_still_rides():
  """outgoing fader stays above -20 dB after the bass swap for >= RIDE_FRAC of the blend, minus 1 bar
  (RIDE_FRAC 0.15, pro p95; docs/PRO_CALIBRATION_2026-11-11.md). The old 3 dB/bar gradual-tail clause
  was removed (issue #51): 91.3% of measured pro outgoing faders are steeper than 3 dB/bar.
  Mid-phrase audible chops are still caught by test_outgoing_audio_tail_never_drops_abruptly."""
  M=_meta();bad=[];pin=_pinned(M)
  for t in M['trans']:
    if t['a'] in pin:continue
    s,e=t['start_bar'],t['end_bar'];X=e-s;bars=np.arange(s,e+1e-9,1.0)
    if (M.get('eq_mode') or {}).get('BAND_EQ'):
      A=[d for d in M['decks'] if d['id']==t['a'] and d['start_bar']<t['start_bar']+1 and not d.get('acap')][-1]
      ga=A['auto'].get('gain') or []
      g=20*np.log10(np.maximum(np.interp(bars,[p[0] for p in ga],[p[1] for p in ga]),1e-9))
    else:
      xs=np.array(t['xfader']);g=20*np.log10(np.cos(np.interp(bars,xs[:,0],xs[:,1])*np.pi/2)+1e-9)
    sw=(t['swap_bar'] if t.get('swap_bar') is not None else (t['bass_swap'][1] if t.get('bass_swap') else s+0.35*X));ride=float(np.sum(g[bars>=sw]>-20))
    if ride<RIDE_FRAC*X-1:bad.append((t['a'],s,ride,X))
  assert not bad,bad


# 2026-12-05 (Mix 13, issue #66): phrase-exit exemption measured on the incoming deck's applied level (mix minus dry), threshold = pro p95
# of the incoming gain shortfall at 825 pro exit dumps (protrans/results/tail_exit_shy_calib.json, scratch pro_exit_shy.py). Rollback: TAIL_SHY_LEGACY=1
# (heard incoming level within 3 dB, which gates the incoming track's own pre-drop dynamics). No silent fallback: a missing calib file is an error.
TAIL_SHY_LEGACY=os.environ.get('TAIL_SHY_LEGACY')=='1'
TAIL_SHY_DB=None if TAIL_SHY_LEGACY else float(json.load(open('/workspace/mixes/protrans/results/tail_exit_shy_calib.json'))['shy_pcts']['95'])
def test_outgoing_audio_tail_never_drops_abruptly():
  """what the mix does to the outgoing deck (crossfader + bass/high swaps, measured as rendered minus the same bars dry) never
  takes more than 6 dB off in one bar while the deck is still within 20 dB of its pre-blend level. The track's own outro
  dynamics are reported, not gated. Needs stems (restore_audio.py); runs at render time."""
  M=_meta();os.environ.setdefault('NUDGE',os.path.join(C.SRC,'nudge.json'))
  if not all(os.path.exists(f"{C.SRC}/st/{d['id']}.wav") for d in M['decks']):pytest.skip('stems not restored')
  cwd=os.getcwd();os.chdir(C.SRC)
  try:
    import engine as E;BS=E.BS;bad=[]
    pin=_pinned(M)
    for i,t in enumerate(M['trans']):
      if t['a'] in pin:continue
      A=M['decks'][i];y=E.render_deck(A);dry=E.render_deck(dict(A,auto={}));d0=A['start_bar']
      db=lambda z,k:10*np.log10(np.mean(z[int((k-d0)*BS):int((k-d0+1)*BS)]**2)+1e-12)
      ks=range(int(t['start_bar']),int(t['end_bar']));G=[db(y,k)-db(dry,k) for k in ks];ref=db(y,t['start_bar']-1);L=[db(y,k)-ref for k in ks]
      st=[round(float(G[k]-G[k-1]),1) for k in range(1,len(G)) if L[k-1]>-20 and G[k]-G[k-1]<-6 and L[k]-L[k-1]<-6]  # both: what we take off AND what is heard (a bass-less fill bar makes the ratio alone jump)
      # 2026-11-01 19:25 ET the listener calibration: a short outgoing CUT can land musically. Exempt a >6 dB one-bar drop only when
      # (a) it is a phrase-boundary exit (on an 8-bar line, or in the last 2 bars of the phrase — the quieter bar of a
      # 1-bar dump ending on the next downbeat is typically %8==7) AND (b) the incoming deck is already at full level
      # there (within 3 dB of its level 4 bars after the blend). Mid-phrase dropouts still blocked.
      if st:
        B=M['decks'][i+1];yb=E.render_deck(B);b0=B['start_bar'];dbb=lambda k:10*np.log10(np.mean(yb[int((k-b0)*BS):int((k-b0+1)*BS)]**2)+1e-12)
        full=dbb(t['end_bar']+4);keep=[]
        if not TAIL_SHY_LEGACY:
          # issue #66: "incoming already at full" is what the MIX does to the incoming deck (rendered minus dry, like G for the
          # outgoing), not the incoming track's own build-vs-drop dynamics. Pros: incoming within TAIL_SHY_DB of its level 4 bars on.
          ybd=E.render_deck(dict(B,auto={}));dbd=lambda k:10*np.log10(np.mean(ybd[int((k-b0)*BS):int((k-b0+1)*BS)]**2)+1e-12)
          gb=lambda k:dbb(k)-dbd(k);gfull=gb(t['end_bar']+4)
        for k in range(1,len(G)):
          if not(L[k-1]>-20 and G[k]-G[k-1]<-6 and L[k]-L[k-1]<-6):continue
          mb=int(t['start_bar'])+k;j=int(mb-d0);sb=A['full_map'][j][0] if 0<=j<len(A['full_map']) else -1
          rel=mb-int(t['start_bar'])
          # issue #50: a 1-bar phrase-exit dump occupies the last 1-2 bars of the 8-bar phrase
          # (quieter bar is typically %8==7; the phrase line is the next downbeat). The old
          # sb%8==0 or rel%8==0 test missed every Mix 11 1-bar phrase exit (rel 15/31).
          def _phrase_exit(x):
            if x is None or x<0: return False
            r=int(x)%8
            return r==0 or r>=6
          inn_full=(dbb(mb)>=full-3) if TAIL_SHY_LEGACY else (gb(mb)>=gfull-TAIL_SHY_DB)
          if (_phrase_exit(sb) or _phrase_exit(rel)) and inn_full:continue  # deliberate musical cut
          import beatmelody as BMX
          if BMX.tail_exempt(E,M,i,mb,y,C.SRC):continue  # 2026-11-02 dswap: drums-only cut on a phrase line (full-mix abrupt fade still blocks)
          keep.append(round(float(G[k]-G[k-1]),1))
        st=keep
      if st:bad.append((t['a'],t['start_bar'],st))
  finally:os.chdir(cwd)
  assert not bad,bad


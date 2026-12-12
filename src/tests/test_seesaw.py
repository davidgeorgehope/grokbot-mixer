"""No see-saw / pumping between decks inside a blend (the listener, Mix 06 28:00 Remedy>Ignite rated 2: 'fighting, fading randomly in and out').
Thresholds in src2/seesaw.py: outgoing deck bar-to-bar rise <= 4.5 dB, summed-level reversals (>=2.5 dB swings) < 4, deck deltas not anti-correlated (r>-0.5 with both >=2 dB rms)."""
import json,os,sys,pytest;sys.path.insert(0,'/workspace/mixes/src2')
import checks as C,seesaw as S
def test_detector_regression():
  m6=json.load(open('/workspace/mixes/src2/mix06i12_meta.json'))
  tid=m6['trans'][8]['a']
  if not os.path.exists(f'/workspace/mixes/src2/st/{tid}.wav'):
    pytest.skip('Mix 06 stems not on this box')
  assert S.blend(m6,8)['fails'], 'Remedy>Ignite (rated 2) must be flagged'
  gold=[r for r in S.check(json.load(open('/workspace/mixes/src2/mix05v2i10_meta.json'))) if r['a'].startswith('j9Au')][0]
  assert not gold['fails'], 'gold Lilies>Just Hold On must pass'

def test_one_bar_accent_is_not_a_lead_trade():
  """Solitude>Strings Of Life (Mix 12 dry/audio): faders monotonic; one 1-bar intro accent then the handoff is not TRADE.
  Raw crossings at rel 12,13,14 (harness 3.2 dB poke, audio RMS 2.9 dB / under TRADE_DB). Thresholds unchanged.
  Remedy-style sustained trades (crossings 12,16,21) still count as 3."""
  # outgoing / incoming dB over the 16-bar blend, from seesaw.deck_bars on the rendered meta
  out=[-19.8,-21.3,-18.3,-18.7,-18.1,-18.3,-18.5,-18.7,-18.8,-19.5,-18.5,-19.0,-20.2,-21.2,-40.8,-62.3]
  inn=[-52.5,-38.4,-27.1,-26.9,-17.6,-26.6,-26.6,-23.9,-19.8,-26.2,-25.9,-25.9,-17.0,-26.0,-25.7,-27.6]
  assert S.flips(out,inn,S.TRADE_DB)==1
  # Remedy>Ignite-like pattern: IN holds 12-15, OUT returns 16, IN again 21
  # (synthetic levels that cross by >3 dB at those bars only)
  import numpy as np
  a=np.full(32,-16.); b=np.full(32,-26.)
  a[12:16]=-26.; b[12:16]=-20.          # IN holds 4
  a[16:21]=-20.; b[16:21]=-24.          # OUT returns 5
  a[21:]=-30.; b[21:]=-20.              # IN to end
  assert S.flips(a,b,S.TRADE_DB)==3
def _scorer(plan):
  import os;cw=os.getcwd();os.chdir('/workspace/mixes/src2')
  try:
    src=open('mix_simple.py').read();sv=sys.argv;sys.argv=['x','--plan',plan,'--out','/dev/null'];ns={'__name__':'t'}
    exec(compile(src[:src.index('LOOK=int(')],'mix_simple.py','exec'),ns);sys.argv=sv;return ns
  finally:os.chdir(cw)
def _rq_plan(win=None):
  p=json.load(open('/workspace/mixes/src2/plan_mix06i12.json'));q=[dict(p[8]),dict(p[9])];q[0].pop('out_win',None)
  if win:q[0]['out_win']=win
  import tempfile;f=tempfile.NamedTemporaryFile('w',suffix='.json',delete=False);json.dump(q,f);f.close();return f.name
def _restore_stems(ids):
  """Mix 06 stems are deleted after delivery (cleanup policy); restore them bit-exact (restore_audio.py) for this test and
  return the ones it created so they are removed again afterwards (2026-11-11: the test failed whenever cleanup had run)"""
  import os,subprocess;st='/workspace/mixes/src2/st';miss=[i for i in ids if not os.path.exists(f'{st}/{i}.wav')]
  if miss:subprocess.run([sys.executable,'restore_audio.py',*miss],cwd='/workspace/mixes/src2',check=True,capture_output=True)
  return [f'{st}/{i}.wav' for i in miss]
def test_loop_fill_is_soft_penalty(monkeypatch):
  """the listener 2026-11-01 (no hard 'never' rules): a loop over a fill (Remedy 160-175, fill 172-175) is still a candidate, just scored worse"""
  if not os.path.exists('/workspace/mixes/src2/st/sObzaBqaBRQ.wav'):
    pytest.skip('Mix 06 stems not on this box')
  monkeypatch.setenv('LX','1')  # unit test of the engine default; a build env (Mix 09 sets LX=0) must not leak into it
  f=_rq_plan();cw=os.getcwd();made=_restore_stems([d['id'] for d in json.load(open(f))])
  try:
    ns=_scorer(f);os.chdir('/workspace/mixes/src2')
    assert ns['loop_dip']('sObzaBqaBRQ',160)>0 and ns['loop_clean']('sObzaBqaBRQ',144)
    cs=ns['pair_cands'](0,0);la=[c for c in cs if c[1]=='la' and c[2]==(176,160)]
    assert la, 'loop over the fill must stay a candidate (soft penalty, not a refusal)'
    assert any(c[1]=='lx' for c in cs), 'beat-only synthetic outro must be offered'
  finally:
    os.chdir(cw);os.unlink(f)
    for w in made:
      if os.path.exists(w):os.remove(w)
def test_beat_outro_is_rendered_before_blend(synthetic_meta, monkeypatch):
  """A synthetic beat-only outro starts before the blend; faders stay monotonic.

  The deleted Remedy/Ignite full render is not a fixture. Check the same engine
  contract on independent sources, without rerunning a historical whole mix.
  """
  import numpy as np, engine as E, soundfile as sf
  M=synthetic_meta;A,B=M['decks'];t=M['trans'][0]
  t['start_bar']=12;t['end_bar']=24
  A['full_map']=[[k,'mix' if k<8 else 'beat'] for k in range(32)]
  xs=np.linspace(12,24,49)
  A['auto']['gain']=[[float(x),float(np.cos((x-12)/12*np.pi/2))] for x in xs]
  B['auto']['gain']=[[float(x),float(np.sin((x-12)/12*np.pi/2))] for x in xs]
  sources=[c for _,c in A['full_map']]
  assert sources.index('beat')<t['start_bar']
  assert all(c=='beat' for c in sources[8:])
  y=E.render_deck(A)
  assert np.isfinite(y).all() and np.max(np.abs(y))>0
  dry=E.render_deck(dict(A,auto={}))
  # Past the source crossfade, the dry outro really is the beat stem, not melody.
  tr=E.track(A['id']);expected=E._bars(tr,[k for k,_ in A['full_map']],tr['st']['beat'],len(dry))
  start=round(9*E.BS)
  # LX_TRIM is a static source trim, so compare after fitting one fixed gain.
  a=expected[start:];b=dry[start:];g=float(np.sum(a*b)/np.sum(a*a))
  assert np.sqrt(np.mean((b-g*a)**2))<1e-5
  levels=np.full(128,-16.)
  monkeypatch.setattr(S,'_beats',lambda _:levels)
  monkeypatch.setattr(S,'_dnb',lambda _:levels)
  assert not S.blend(M,0)['fails']
  for d,up in ((A,False),(B,True)):
    diff=np.diff(np.array(d['auto']['gain'])[:,1])
    assert (diff>=-1e-9).all() if up else (diff<=1e-9).all()

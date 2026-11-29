"""X1 crossfader guardrail (the listener 2026-10-28): one monotonic x(t) per blend, deck gains only from x."""
import os,json,re,sys,numpy as np,pytest
sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC=os.environ.get('MIX_SRC','/workspace/mixes/src2');NAME=os.environ.get('MIX_NAME','mixS');BAR=4*60/174.0
src=open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),'guardrails.py')).read()
ns={'np':np,'__file__':os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),'guardrails.py')};exec(src[src.index('def x1_check'):src.index('x1_check(M,fail,BAR)')],ns);x1=ns['x1_check']
def run(M):
  f=[];x1(M,lambda *a,**k:f.append(a),BAR);return f
def synth(xs):
  return dict(trans=[dict(a='A',b='B',start_bar=0,end_bar=16,xfader=xs)],decks=[
    dict(id='A',start_bar=-10,end_bar=16,auto={'gain':[[p[0],float(np.cos(p[1]*np.pi/2))] for p in xs]}),
    dict(id='B',start_bar=0,end_bar=40,auto={'gain':[[p[0],float(np.sin(p[1]*np.pi/2))] for p in xs]})])
def test_x1_passes_linear_equal_power():
  assert run(synth([[k/4,k/64] for k in range(65)]))==[]
def test_x1_fails_non_monotonic():
  xs=[[k/4,k/64] for k in range(65)];xs[30][1]=0.2
  assert run(synth(xs))
def test_x1_fails_steep_step():
  # mid-phrase (bar 4); a slam on an 8-bar line is a legal phrase-boundary exit (issue #50)
  xs=[[0,0],[3.9,0],[4,1],[16,1]]
  assert run(synth(xs))

def _lin_db(bars, db):
  return [[b, float(10**(d/20))] for b,d in zip(bars,db)]

def test_x1_passes_one_bar_phrase_exit():
  """A 1-bar outgoing dump in the last bars of a 16-bar blend (Mix 11 shape: steepest beat at 13.75, floor by 16) is legal."""
  xs=[[0,0],[16,1]]
  M=synth([[k/4,k/64] for k in range(65)])
  # outgoing: hold ~0 dB through 13.5, then 1-bar dump to the floor at 16 (phrase line); incoming already full
  out_b=[0,13.5,13.75,14.0,14.25,14.5,15.0,15.5,16.0]
  out_db=[0,0,-3.8,-12.4,-20.8,-24,-30,-60,-120]
  inn_b=[0,16]; inn_db=[0,0]
  M['decks'][0]['auto']['gain']=_lin_db(out_b,out_db)
  M['decks'][1]['auto']['gain']=_lin_db(inn_b,inn_db)
  M['trans'][0]['xfader']=xs
  assert run(M)==[], run(M)

def test_x1_fails_mid_phrase_outgoing_dump():
  """The same 1-bar dump in the middle of the phrase (bars 3.75-5) is still a dropout."""
  xs=[[0,0],[16,1]]
  M=synth([[k/4,k/64] for k in range(65)])
  out_b=[0,3.5,3.75,4.0,4.25,4.5,5.0,5.5,16.0]
  out_db=[0,0,-3.8,-12.4,-20.8,-24,-30,-60,-120]
  M['decks'][0]['auto']['gain']=_lin_db(out_b,out_db)
  M['decks'][1]['auto']['gain']=_lin_db([0,16],[0,0])
  M['trans'][0]['xfader']=xs
  assert run(M)

def test_x1_passes_incoming_one_bar_rise():
  """A learned 1-bar incoming rise (even mid-window) is not a dropout."""
  xs=[[0,0],[16,1]]
  M=synth([[k/4,k/64] for k in range(65)])
  M['decks'][0]['auto']['gain']=_lin_db([0,16],[0,-0.2])  # outgoing barely moves
  # incoming: silence until 5.5, 1-bar rise to hold (Mix 11 32-bar inn shape, scaled)
  inn_b=[0,5.5,5.75,6.0,6.25,6.5,16]
  inn_db=[-120,-24,-20.9,-14.4,-8.2,-6.0,0]
  M['decks'][1]['auto']['gain']=_lin_db(inn_b,inn_db)
  M['trans'][0]['xfader']=xs
  assert run(M)==[], run(M)
def test_x1_fails_extra_automation():
  M=synth([[k/4,k/64] for k in range(65)]);M['decks'][0]['auto']['voc']=[[4,1],[5,0.2]]
  assert run(M)
def bass(M,swap=(7,9),steps=16,up_extra=None):
  c0,c1=swap
  def r(up):return [[c0+(c1-c0)*j/steps,float((1-np.cos(np.pi*j/steps))/2 if up else (1+np.cos(np.pi*j/steps))/2)] for j in range(steps+1)]
  M['decks'][0]['auto']['low']=r(False);M['decks'][1]['auto']['low']=r(True)+(up_extra or []);return M
def test_x1_passes_one_smooth_bass_swap():
  assert run(bass(synth([[k/4,k/64] for k in range(65)])))==[]
def test_x1_fails_bass_swap_too_fast():
  assert run(bass(synth([[k/4,k/64] for k in range(65)]),swap=(8,8.25),steps=2))
def test_x1_fails_bass_swap_too_long():
  assert run(bass(synth([[k/4,k/64] for k in range(65)]),swap=(4,12)))
def test_x1_fails_second_bass_move():
  assert run(bass(synth([[k/4,k/64] for k in range(65)]),up_extra=[[12,1],[13,0.3],[14,1]]))
def test_x1_fails_bass_move_outside_blend():
  M=bass(synth([[k/4,k/64] for k in range(65)]),up_extra=[[30,1],[31,0.5],[32,1]]);assert run(M)
def test_x1_passes_bass_swap_at_35pct():
  assert run(bass(synth([[k/4,k/64] for k in range(65)]),swap=(4.5,6.5)))==[]
def test_x1_fails_bass_swap_not_tied_to_crossfader():
  assert run(bass(synth([[k/4,k/64] for k in range(65)]),swap=(13,15)))

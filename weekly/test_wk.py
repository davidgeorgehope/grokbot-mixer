"""Rule-based ladder logic (no audio): ranking, severity, phase boundaries, selection, mac_free failure semantics.
run: python3 -m pytest -q weekly/test_wk.py"""
import json,os,subprocess,sys,time,datetime
sys.path.insert(0,os.path.dirname(__file__))
import wk

def C(tag,ok,n,sev,length,plan='/etc/hostname'):
  return dict(tag=tag,kind='search',parent=None,ok=ok,n_fails=n,sev=sev,len_min=length,plan=plan,fails=[],infra=[],at=wk.iso())

def test_rank_prefers_window_then_pass_then_fewest_then_mildest_then_closest_to_60():
  L=dict(cands={c['tag']:c for c in[C('long',True,0,0,66.0),C('f1sev5',False,1,5,60.0),C('f2sev2',False,2,2,60.0),C('f1sev1',False,1,1,58.0),C('pass57',True,0,0,57.0),C('pass61',True,0,0,61.0)]},rejected={})
  assert wk.best(L,need_ok=True)['tag']=='pass61'      # in window, passes, |61-60| < |57-60|; 66 min is outside [55,65]
  del L['cands']['pass61'];del L['cands']['pass57']
  assert wk.best(L,need_ok=True) is None               # nothing passes inside the window -> keep laddering
  assert wk.best(L)['tag']=='f1sev1'                   # phase C: fewest failing blends, then the mildest
  L['rejected']['f1sev1']='tests'
  assert wk.best(L)['tag']=='f1sev5'

def test_out_of_window_only_when_nothing_else():
  L=dict(cands={'a':C('a',True,0,0,54.0),'b':C('b',False,3,9,56.0)},rejected={})
  assert wk.best(L)['tag']=='b'

def test_severity():
  assert wk.blend_sev(['E4'])==1 and wk.blend_sev(['test_mixdown_beats_aligned_every_overlap_bar','E4'])==5
  assert wk.blend_sev(['something_new'])==3 and wk.blend_sev([])==3

def test_phases(tmp_path,monkeypatch):
  monkeypatch.setattr(wk,'R',str(tmp_path));os.makedirs(tmp_path/'deliver',exist_ok=True)
  dl=datetime.datetime(2026,12,12,6,0,tzinfo=wk.ET)
  wk.init(14,dl.isoformat(),(dl-datetime.timedelta(hours=9,minutes=30)).isoformat())
  r=wk.Run(14)
  assert r.phase((dl-datetime.timedelta(hours=3,minutes=1)).timestamp())=='A'
  assert r.phase((dl-datetime.timedelta(hours=2)).timestamp())=='B'
  assert r.phase((dl-datetime.timedelta(minutes=89)).timestamp())=='C'

def test_mac_free_unreachable_is_not_zero(tmp_path):
  env=dict(os.environ,PATH=f'{tmp_path}:{os.environ["PATH"]}')
  (tmp_path/'ssh').write_text('#!/bin/sh\nexit 255\n');(tmp_path/'ssh').chmod(0o755)
  p=subprocess.run(['bash',os.path.join(os.path.dirname(__file__),'mac_free.sh')],capture_output=True,text=True,env=env)
  assert p.returncode==3 and p.stdout.strip()==''

def test_env_loaded_only_in_process():
  """the Mix 13 bug: sourcing env inside $( ) leaves the caller without it; run_env.sh puts it in the exec'd process"""
  p=subprocess.run(['bash','-c','x=$(. /workspace/mixes/weekly/env.sh; echo ok); python3 -c "import os;print(os.environ.get(\'WK_ENV\'))"'],capture_output=True,text=True)
  assert p.stdout.strip()=='None'
  p=subprocess.run(['/workspace/mixes/weekly/run_env.sh','python3','-c','import os;print(os.environ["WK_ENV"],os.environ["MASTER_TP_TARGET"],os.environ.get("LATE_IN_BASS"))'],capture_output=True,text=True)
  assert p.stdout.split()==['live-v1','-1.2','None']
  p=subprocess.run(['python3','/workspace/mixes/weekly/job.py','gate','/dev/null'],capture_output=True,text=True,env={k:v for k,v in os.environ.items() if k!='WK_ENV'})
  assert p.returncode!=0 and 'live env not loaded' in p.stderr

def test_blend_gate_infra_errors_are_not_blend_verdicts():
  """#70: harness breakage is detected (then retried, never cached); real check fails are not infra"""
  sys.path.insert(0,'/workspace/mixes/src2');import blend_gate as BG
  assert BG.infra_errors(dict(error='Traceback ... FileNotFoundError'),[],[])
  assert BG.infra_errors({},[dict(test='_runner',status='error',msg='x')],[])
  assert BG.infra_errors({},[],[dict(check='E4',msg='clip loudness unreadable')])
  assert BG.infra_errors({},[dict(test='test_true_peak',status='error',msg='IndexError: index 0 is out of bounds')],[])
  assert not BG.infra_errors(dict(failures=[dict(check='N1')]),[dict(test='test_no_vocal_clash',status='fail',msg='clash 3 bars')],[dict(check='E4',msg='12 bars more than 6 dB under')])

def test_alive_reaps_finished_children():
  """dry-run bug: a finished child stayed a zombie and looked alive forever"""
  p=subprocess.Popen(['true']);time.sleep(0.5)
  assert wk.alive(p.pid) is False
  q=subprocess.Popen(['sleep','5']);assert wk.alive(q.pid) is True;q.kill();time.sleep(0.3);assert wk.alive(q.pid) is False

def test_idle_ladder_launches_one_job_into_the_buffer(monkeypatch):
  monkeypatch.setattr(wk,'mem_avail_mb',lambda:wk.MEM_PER_JOB_MB+100)
  L=dict(jobs={},last_launch=0)
  assert wk.slot_free(L)                                # nothing running: one job may use the buffer
  L['jobs']['x']=dict(state='running')
  assert not wk.slot_free(L)                            # second job must respect the buffer

def test_next_job_skips_finished_identical_fingerprint_and_returns_none(tmp_path,monkeypatch):
  r=type('R',(),{})();r.D=str(tmp_path);r.n=14;r.run=dict(table=str(tmp_path/'t.json'),table_wide=str(tmp_path/'tw.json'))
  r.t_render=lambda:10**12;r.phase=lambda:'A';r.log=lambda *a,**k:None
  (tmp_path/'crate_ok.txt').write_text('a\n');(tmp_path/'base.json').write_text('{}');(tmp_path/'window_ban.json').write_text('{}')
  (tmp_path/'jobs').mkdir();monkeypatch.setattr(wk,'shipped_plans',lambda: [])
  L=dict(jobs={},cands={},rejected={},rounds=dict(A=0,B=0),grid_i=dict(A=0,B=0),bans=[],requeue=[])
  first=wk.next_job(r,L);assert first and first[0]=='quick'
  # a finished job already recorded every grid fingerprint at the current SEARCH_REV
  for i,v in enumerate(wk.GRID):
    tag=f'a0v{i}';fp=[wk.SEARCH_REV,v['min'],v.get('beam',400),'base','crate_ok.txt',[[a,b] for a,b in sorted((v.get('env') or {}).items())]]
    params=dict(fp=fp);(tmp_path/'jobs'/f'{tag}.params.json').write_text(__import__('json').dumps(params))
    L['jobs'][tag]=dict(state='done',kind='search',params=str(tmp_path/'jobs'/f'{tag}.params.json'))
  L['jobs']['quick']=dict(state='done',kind='search',params=str(tmp_path/'jobs'/'a0v0.params.json'))
  assert wk.next_job(r,L) is None

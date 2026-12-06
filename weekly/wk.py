#!/usr/bin/env python3
"""Weekly mix pipeline: rule-based, resumable, mix-agnostic. the listener's rules (2026-12-04/05), in code:
  * deliver SOMETHING by the deadline (Saturday 06:00 ET); target 60 min, accept [55, 65]; adding tracks is fine
  * spend compute: parallel search/repair variants, sized to free RAM with a buffer, re-checked before every launch
  * start Friday ~20:30 ET as a runjob chain (webhook on exit); the coded watchdog relaunches a dead/stalled driver or job
Deadline ladder (times relative to the deadline D):
  A  start .. D-3h    quick search first (always something early), then repairs of the best gated plans, then the search grid; re-rounds carry bans
  B  D-3h .. D-1.5h   widen the crate (+library tracks, new pair table); repairs may swap/insert tracks from the wide crate; searches on it
  C  D-1.5h ..        stop the ladder, render the best plan (in [55,65], fewest then mildest gate fails), test it, deliver it,
                      log every failing blend loudly in REPORT.md and file a GitHub issue. Release-test fails before C send the plan back.
usage:
  wk.py init N --deadline 'YYYY-MM-DD HH:MM' [--start ...] [--crate FILE --titles FILE] [--sim --swap-min M --render-min M]
  wk.py launch N [--until STAGE]   start the driver under jobs/runjob.sh (setsid nohup, webhook on exit); no-op if it is alive
  wk.py drive N [--until STAGE]    (internal) the driver
  wk.py preflight N                crate+fetch+preflight+table only (the Friday 18:30 preflight)
  wk.py watchdog                   one watchdog pass over every open run
  wk.py daemon | ensure            the 2-minute schedule+watchdog loop (ensure: start it if it is not running)
  wk.py status N"""
import json,os,sys,time,subprocess,signal,fcntl,glob,datetime,statistics,shutil,re
from zoneinfo import ZoneInfo
R='/workspace/mixes';WK=f'{R}/weekly';SRC2=f'{R}/src2';ET=ZoneInfo('America/New_York')
LEN_LO,LEN_HI,LEN_TARGET=55.0,65.0,60.0
SWAP_S,RENDER_S=3*3600,int(1.5*3600)
MEM_BUFFER_MB,MEM_PER_JOB_MB,LAUNCH_GAP_S=3000,2500,60
MAX_JOBS=os.cpu_count() or 4
STALL_S=dict(search=25*60,repair=25*60,table=55*60,gate=25*60)          # no log growth this long = stalled
CAP_S=dict(search=75*60,repair=75*60,table=90*60,gate=50*60)            # hard runtime cap per job
HB_STALE_S=600                                                          # watchdog: driver heartbeat older than this = hung
STAGES=['crate','fetch','preflight','table','ladder','ml','render','tests','deliver_audio','report','icloud','backup','visuals','youtube']
SIM_SKIP={'icloud','backup','visuals','youtube'}
# search grid: Mix 13's settings first, then length/coverage/drop variants (all inside the release rules; nothing loosened).
# DROP_FRAC in env is diagnostic only (2026-12-06): plan_search hard-gates drop landings with data_limits.land_floor, matching the release test, not n*1/3.
GRID=[dict(min=60,env=dict(BW='200,800',DROP_FRAC='0.333',SOFT='0',FRESHPEN='120',REUSEPEN='150'),beam=400),
      dict(min=57,env=dict(BW='200,800',DROP_FRAC='0.333',SOFT='0',FRESHPEN='120',REUSEPEN='150'),beam=400),
      dict(min=55,env=dict(BW='200,800',DROP_FRAC='0.333',SOFT='1',FRESHPEN='120',REUSEPEN='150'),beam=400),
      dict(min=58,env=dict(BW='100,400',DROP_FRAC='0.25',SOFT='0',FRESHPEN='120',REUSEPEN='150'),beam=400),
      dict(min=57,env=dict(BW='300,1200',DROP_FRAC='0.4',SOFT='0',FRESHPEN='60',REUSEPEN='80'),beam=500),
      dict(min=56,env=dict(BW='200,800',DROP_FRAC='0.333',SOFT='1',FRESHPEN='60',REUSEPEN='80'),beam=600),
      dict(min=60,env=dict(BW='0,60,200',DROP_FRAC='0.333',SOFT='0',FRESHPEN='120',REUSEPEN='150'),beam=300),
      dict(min=62,env=dict(BW='200,800',DROP_FRAC='0.333',SOFT='0',FRESHPEN='120',REUSEPEN='150'),beam=400)]
SEARCH_REV='land_floor_lv'  # bump when plan_search hard gates change; a finished identical fingerprint is not launched again
QUICK=dict(min=55,env=dict(BW='200,800',DROP_FRAC='0.333',SOFT='1',FRESHPEN='120',REUSEPEN='150'),beam=200,verify=4,dry_budget_s=600)
# how bad a failing blend sounds (max over its checks); unknown checks count 3. Ranking: fewest failing blends, then this sum.
SEV={**{k:5 for k in('test_mixdown_beats_aligned_every_overlap_bar','test_downbeats_aligned','test_beat_drift_across_transitions','N1','G1',
        'test_backbeats_line_up_through_every_blend','test_no_half_beat_blends','test_no_key_clash')},
     **{k:4 for k in('test_no_vocal_clash','test_bass_never_doubles','V1','L1','test_no_seesaw_between_decks','test_x1_on_mix','test_high_swap_no_doubled_highs')},
     **{k:2 for k in('test_no_bass_gap_in_overlaps','test_no_level_dip_at_swap','test_no_abrupt_cuts','test_no_unintentional_energy_drops',
        'test_phrase_swaps_land_on_phrase_boundary','test_high_swaps_on_phrase_apart_from_bass','test_echo_tail_lands_on_phrase_boundary',
        'test_echo_tail_clear_of_incoming_kick','test_echo_tail_no_level_jump','test_echo_tail_decays_within_4_bars','test_echo_out_leaves_dry_deck_identical')},
     **{k:1 for k in('E4','C2','E1','E2','O1','test_outgoing_audio_tail_never_drops_abruptly','test_outgoing_fader_still_rides',
        'test_no_long_drums_only_stretch','test_loops_only_repeat_the_phrase_just_played')}}
def blend_sev(checks):return max([SEV.get(c,3) for c in checks] or [3])

# ---------------- small helpers ----------------
def ddir(n):return f'{R}/deliver/{n}'
def load(p,d=None):
  try:return json.load(open(p))
  except FileNotFoundError:return d
def dump(p,o):
  tmp=f'{p}.tmp{os.getpid()}';json.dump(o,open(tmp,'w'),indent=1,default=str);os.replace(tmp,p)
def et(t=None):return datetime.datetime.fromtimestamp(t or time.time(),ET)
def iso(t=None):return et(t).isoformat(timespec='seconds')
def parse_et(s):
  d=datetime.datetime.fromisoformat(s);d=d if d.tzinfo else d.replace(tzinfo=ET);return d.timestamp()
def boot_id():
  try:return open('/proc/sys/kernel/random/boot_id').read().strip()
  except OSError:return ''
def mono_age(j,path):
  """(seconds since the job's log last grew, seconds since launch), both on CLOCK_MONOTONIC. The box wall clock steps by tens of minutes (2026-12-06:
  searches were 'KILLED (no output 2638s)' while running), so mtime-vs-time.time() can never be trusted; growth is observed on every harvest pass."""
  m=time.monotonic();b=boot_id()
  if j.get('boot')!=b:j.update(boot=b,mono0=m,seen_size=-1,seen_mono=m)   # first sight (or a reboot): the clocks start now
  try:sz=os.path.getsize(path)
  except OSError:sz=-1
  if sz!=j['seen_size']:j['seen_size']=sz;j['seen_mono']=m
  return m-j['seen_mono'],m-j['mono0']
def mem_avail_mb():
  for l in open('/proc/meminfo'):
    if l.startswith('MemAvailable:'):return int(l.split()[1])//1024
def alive(pid):
  """running (not a zombie). Dry run 2026-12-05: jobs the driver had spawned exited but stayed zombies (never reaped), os.kill(pid,0) still
  succeeded, so finished jobs were never harvested and later 'killed as stalled'. Reap our own children; read /proc state for adopted ones."""
  pid=int(pid)
  try:
    if os.waitpid(pid,os.WNOHANG)[0]==pid:return False
  except ChildProcessError:pass
  try:return open(f'/proc/{pid}/stat').read().rsplit(')',1)[1].split()[0]!='Z'
  except (FileNotFoundError,ProcessLookupError,IndexError):return False
def killpg(pid):
  try:os.killpg(os.getpgid(int(pid)),signal.SIGTERM);time.sleep(3);os.killpg(os.getpgid(int(pid)),signal.SIGKILL)
  except Exception:pass

class Run:
  def __init__(s,n):
    s.n=int(n);s.D=ddir(n);s.run=load(f'{s.D}/run.json')
    if not s.run:sys.exit(f'no run {n}: wk.py init {n} first')
    os.makedirs(f'{s.D}/jobs',exist_ok=True);os.makedirs(f'{s.D}/logs',exist_ok=True)
  # times
  @property
  def deadline(s):return parse_et(s.run['deadline'])
  def t_swap(s):return s.deadline-s.run.get('swap_s',SWAP_S)
  def t_render(s):return s.deadline-s.run.get('render_s',RENDER_S)
  def phase(s,t=None):
    t=t or time.time();return 'A' if t<s.t_swap() else ('B' if t<s.t_render() else 'C')
  # state files
  def status(s):return load(f'{s.D}/STATUS.json') or dict(mix=s.n,stages={k:dict(state='pending') for k in STAGES},notes={})
  def set_stage(s,st,state,note=None):
    S=s.status();x=S['stages'].setdefault(st,{});x['state']=state;x['at']=iso()
    if note is not None:x['note']=note
    S['updated']=iso();dump(f'{s.D}/STATUS.json',S);s.log(f'[{st}] {state}'+(f' - {note}' if note else ''))
  def stage(s,st):return s.status()['stages'].get(st,{}).get('state','pending')
  def ladder(s):return load(f'{s.D}/ladder.json') or dict(jobs={},cands={},rejected={},rounds=dict(A=0,B=0),grid_i=dict(A=0,B=0),bans=[],selected=None,last_launch=0)
  def save_ladder(s,L):dump(f'{s.D}/ladder.json',L)
  def log(s,msg):
    line=f'{et().strftime("%a %H:%M:%S")} ET {msg}';print(line,flush=True)
    with open(f'{s.D}/ladder.log','a') as f:f.write(line+'\n')
  def heartbeat(s):
    open(f'{s.D}/heartbeat','w').write(f'{time.time():.0f} {iso()} pid={os.getpid()}\n')
    dump(f'{s.D}/heartbeat.mono',dict(mono=time.monotonic(),boot=boot_id()))   # watchdog reads this one (wall-clock steps must not look like a hung driver)
  # outward
  def notify(s,event,text):
    s.log(f'NOTIFY {event}: {text[:300]}')
    if s.run.get('sim'):return
    env=dict(os.environ)
    f=os.path.expanduser('~/.config/dj/webhook.env')
    if not env.get('JOB_WEBHOOK_URL') and os.path.exists(f):
      for l in open(f):
        l=l.strip().removeprefix('export ')
        if '=' in l and not l.startswith('#'):k,v=l.split('=',1);env[k]=v.strip().strip('"\'')
    if env.get('JOB_WEBHOOK_URL'):
      hdr=['-H','Content-Type: application/json']+(['-H',f"Authorization: Bearer {env['JOB_WEBHOOK_KEY']}"] if env.get('JOB_WEBHOOK_KEY') else [])
      subprocess.run(['curl','-s','-m','20','-X','POST',*hdr,'-d',json.dumps(dict(job=f'weekly{s.n}-{event}',status='done',rc=0,tail=text[-1500:])),env['JOB_WEBHOOK_URL']],capture_output=True)
  def file_issue(s,title,body):
    if s.run.get('sim'):
      with open(f'{s.D}/issues_would_file.md','a') as f:f.write(f'## {title}\n\n{body}\n\n')
      s.log(f'(sim) issue not filed: {title}');return 'sim'
    env=dict(os.environ)
    for l in open(os.environ.get('GH_ENV_FILE',os.path.expanduser('~/.config/cyber/github.env'))):
      l=l.strip().removeprefix('export ')
      if '=' in l and not l.startswith('#'):k,v=l.split('=',1);env[k]=v.strip().strip('"\'')
    env.setdefault('GH_TOKEN',env.get('GITHUB_TOKEN',''))
    ex=subprocess.run(['gh','issue','list','-R','davidgeorgehope/yt-dj-crate','--state','open','--search',title,'--json','title,url'],capture_output=True,text=True,env=env)
    for i in json.loads(ex.stdout or '[]'):
      if i['title']==title:s.log(f'issue exists {i["url"]}');return i['url']
    r=subprocess.run(['gh','issue','create','-R','davidgeorgehope/yt-dj-crate','--title',title,'--body',body],capture_output=True,text=True,env=env)
    url=(r.stdout.strip().splitlines() or ['?'])[-1];s.log(f'ISSUE filed {url}' if r.returncode==0 else f'ISSUE FILING FAILED: {r.stderr[-200:]}');return url

  # a stage subprocess with heartbeat, timeout and stall kill
  def run_stage(s,name,cmd,timeout,stall=None,env=None):
    lf=f'{s.D}/logs/{name}.log';s.log(f'[{name}] $ {" ".join(cmd)}')
    with open(lf,'a') as f:
      f.write(f'\n===== {iso()} {" ".join(cmd)}\n');f.flush()
      p=subprocess.Popen(cmd,stdout=f,stderr=subprocess.STDOUT,cwd=R,start_new_session=True,env={**os.environ,**(env or {})})
    t0=time.time()
    while p.poll() is None:
      s.heartbeat();time.sleep(10)
      age=time.time()-os.path.getmtime(lf)
      if time.time()-t0>timeout or (stall and age>stall):
        s.log(f'[{name}] KILL: {"timeout" if time.time()-t0>timeout else f"stalled {age:.0f}s without output"}');killpg(p.pid);p.wait();return 124
    return p.returncode

# ---------------- crate ----------------
def shipped_plans():return [l.strip() for l in open(f'{WK}/shipped_plans.txt') if l.strip() and not l.startswith('#')]
def usage_counts(k=5):
  U={}
  for p in shipped_plans()[-k:]:
    f=p if p.startswith('/') else f'{SRC2}/{p}'
    for x in load(f,[]):U[x['id']]=U.get(x['id'],0)+1
  return U
def library_titles():
  T={}
  for f in sorted(glob.glob(f'{R}/mix*/titles.json'))+sorted(glob.glob(f'{R}/deliver/*/titles.json')):
    try:T.update(json.load(open(f)))
    except Exception:pass
  return T
def eligible():
  """analysed, playable, keyed tracks (plan_search.crate()'s own rule without a pinned crate)"""
  sys.path.insert(0,f'{R}/src/tests');os.environ.setdefault('MIX_SRC',SRC2);cwd=os.getcwd();os.chdir(SRC2)
  try:
    import checks as C;K=C.keys()
    return {b for b in (os.path.basename(f)[:-5] for f in glob.glob('st/*.json')) if b in K and os.path.exists(f'st/{b}.wav')}
  finally:os.chdir(cwd)
def vetted_pool():
  """tracks a crate already accepted on taste (every earlier crate file), that are still analysed/playable/keyed"""
  P=set()
  for f in glob.glob(f'{R}/mix*/crate*.txt')+glob.glob(f'{R}/deliver/*/crate.txt'):P|=set(open(f).read().split())
  return P&eligible()
def base_entries(ids):
  """per-track plan kw (pre/build/anchor) from the newest base plan that has the track; else the planner's own default"""
  B={}
  for f in sorted(glob.glob(f'{SRC2}/plan_mix*_base.json'),key=os.path.getmtime)+sorted(glob.glob(f'{R}/deliver/*/base*.json'),key=os.path.getmtime):
    for p in load(f,[]):B[p['id']]=p
  out=[]
  for i,b in enumerate(ids):
    p=dict(B.get(b,{'id':b,'kw':{'pre':16,'build':True}}));p['tech']='first' if i==0 else 'blend';p.pop('out_win',None);out.append(p)
  return out
def st_crate(r):
  D=r.D
  if os.path.exists(f'{D}/crate.txt'):
    r.set_stage('crate','done',f'curated crate.txt ({len(open(f"{D}/crate.txt").read().split())} tracks)')
  else:
    U=usage_counts();pool=sorted(vetted_pool(),key=lambda b:(U.get(b,0),b))[:int(r.run.get('crate_n',60))]
    open(f'{D}/crate.txt','w').write('\n'.join(pool)+'\n')
    r.set_stage('crate','done',f'AUTO crate: {len(pool)} vetted tracks, least used in the last 5 shipped mixes first (no curated crate.txt was given)')
  ids=open(f'{D}/crate.txt').read().split()
  if not os.path.exists(f'{D}/titles.json'):
    T=library_titles();dump(f'{D}/titles.json',{b:T.get(b,b) for b in ids})
  dump(f'{D}/base.json',base_entries(ids))
  return True

def st_fetch(r):
  ids=open(f'{r.D}/crate.txt').read().split()
  rc=r.run_stage('fetch',[sys.executable,f'{SRC2}/restore_audio.py',*ids],timeout=3600,stall=1200)
  miss=[b for b in ids if not os.path.exists(f'{SRC2}/st/{b}.wav')]
  r.set_stage('fetch','done',f'restore rc={rc}; tracks without audio (dropped by preflight): {miss}');return True

def st_preflight(r):
  refetch=['--refetch'] if time.time()<r.deadline-8*3600 else []   # refetch (#69) only with >8 h to go
  rc=r.run_stage('preflight',[f'{WK}/run_env.sh',sys.executable,f'{WK}/preflight.py',r.D,*refetch],timeout=5400,stall=1800)
  P=load(f'{r.D}/preflight.json',{})
  if rc!=0:
    if 'crate_size' in P.get('fail',[]) and not r.run.get('crate_grown'):
      ids=open(f'{r.D}/crate.txt').read().split();U=usage_counts()
      add=sorted(vetted_pool()-set(ids),key=lambda b:(U.get(b,0),b))[:40]
      open(f'{r.D}/crate.txt','w').write('\n'.join(ids+add)+'\n');T=load(f'{r.D}/titles.json',{});L=library_titles();T.update({b:L.get(b,b) for b in add})
      dump(f'{r.D}/titles.json',T);dump(f'{r.D}/base.json',base_entries(ids+add));r.run['crate_grown']=True;dump(f'{r.D}/run.json',r.run)
      r.log(f'LOUD: crate too small, grew it by {len(add)} vetted library tracks; re-running preflight');return st_preflight(r)
    r.set_stage('preflight','failed',f'HARD FAIL {P.get("fail")} - see preflight.json');return False
  warn={k:v for k,v in P['checks'].items() if v['status']=='warn'}
  r.set_stage('preflight','done','pass'+(f'; WARN {list(warn)}' if warn else ''));return True

def st_table(r):
  p=dict(tag=f'm{r.n}table',crate=f'{r.D}/crate_ok.txt',base=f'{r.D}/base.json',table=r.run['table'],window_ban=f'{r.D}/window_ban.json',result=f'{r.D}/jobs/table.result.json')
  dump(f'{r.D}/jobs/table.params.json',p)
  rc=r.run_stage('table',[f'{WK}/run_env.sh',sys.executable,f'{WK}/job.py','table',f'{r.D}/jobs/table.params.json'],timeout=CAP_S['table'],stall=STALL_S['table'])
  res=load(p['result'],{})
  if rc or res.get('error'):r.set_stage('table','failed',f'rc={rc} {res.get("error")}');return False
  # bob16 needs the table: re-run preflight's crate pass now (fulllen is cached, refetch not repeated)
  r.run_stage('preflight-bob16',[f'{WK}/run_env.sh',sys.executable,f'{WK}/preflight.py',r.D],timeout=1800,stall=900)
  r.set_stage('table','done',f"{res.get('tracks')} tracks, window bans {res.get('window_ban_pairs')}");return True

# ---------------- the ladder ----------------
def cand_from(tag,res,kind,parent=None,table='base'):
  fails=res.get('fails') or []
  return dict(tag=tag,kind=kind,parent=parent,table=table,plan=res.get('plan'),len_min=res.get('len_min'),ok=bool(res.get('ok')),
              n_fails=len(fails),sev=sum(blend_sev(f['checks']) for f in fails),fails=fails,infra=res.get('infra') or [],at=iso())
def in_window(c):return c.get('len_min') is not None and LEN_LO<=c['len_min']<=LEN_HI
def rank_key(c):return (not in_window(c),not c['ok'],c['n_fails'],c['sev'],abs((c.get('len_min') or 0)-LEN_TARGET),c['tag'])
def best(L,need_ok=False):
  C=[c for t,c in L['cands'].items() if t not in L['rejected'] and c.get('plan') and os.path.exists(c['plan']) and (c['ok'] or not need_ok)]
  if need_ok:C=[c for c in C if in_window(c)]
  return min(C,key=rank_key) if C else None

def launch_job(r,L,tag,kind,params):
  params.update(tag=tag,result=f'{r.D}/jobs/{tag}.result.json')
  if os.path.exists(params['result']):os.remove(params['result'])
  pf=f'{r.D}/jobs/{tag}.params.json';dump(pf,params);lf=f'{r.D}/jobs/{tag}.log'
  with open(lf,'w') as f:
    # the quick plans get the CPU first (dry run 2026-12-05: 8 equal jobs on 8 busy cores held the quick search to 25+ min); the rest run at nice 10
    nice=0 if tag.startswith('quick') else 10
    p=subprocess.Popen([f'{WK}/run_env.sh',sys.executable,f'{WK}/job.py',kind,pf],stdout=f,stderr=subprocess.STDOUT,cwd=SRC2,start_new_session=True,preexec_fn=lambda:os.nice(nice))
  prev=L['jobs'].get(tag,{})
  L['jobs'][tag]=dict(kind=kind,pid=p.pid,started=time.time(),state='running',attempt=prev.get('attempt',0)+1,log=lf,params=pf)
  L['last_launch']=time.time();r.log(f'[ladder] launch {tag} ({kind}) pid={p.pid} mem_avail={mem_avail_mb()}MB running={sum(j["state"]=="running" for j in L["jobs"].values())}')

def harvest(r,L):
  wban=load(f'{r.D}/window_ban.json',{})
  for tag,j in L['jobs'].items():
    if j['state']!='running':continue
    p=load(f'{j["params"]}');res=load(p['result']) if p else None
    if res is not None and not alive(j['pid']):
      j['state']='done';j['finished']=time.time()
      if res.get('error'):j['state']='error';r.log(f'[ladder] {tag} ERROR {res["error"][:300]}')
      if p.get('window_ban') and os.path.exists(p['window_ban']) and p['window_ban']!=f'{r.D}/window_ban.json':   # merge the job's seesaw bans
        for k,v in load(p['window_ban'],{}).items():
          l=wban.setdefault(k,[]);[l.append(w) for w in v if w not in l]
      if res.get('plan') and 'fails' in res:
        c=cand_from(tag,res,j['kind'],p.get('parent'),p.get('table_name','base'));L['cands'][tag]=c
        for f in c['fails']:
          if 'infra_error' not in f['checks'] and f['pair'] not in L['bans']:L['bans'].append(f['pair'])   # a real audio test proved the pair bad
        r.log(f"[ladder] {tag} -> plan {c['len_min']} min, {'GATE PASS' if c['ok'] else 'fails '+str([(f['pair'],f['checks'][:3]) for f in c['fails']])}"+(f" INFRA {c['infra']}" if c['infra'] else ''))
      elif not res.get('error'):r.log(f'[ladder] {tag} produced no plan ({ {k:v for k,v in res.items() if k in ("infeasible","no_plan","search_rc","repair_rc")} })')
      continue
    if not alive(j['pid']):
      j['state']='dead';r.log(f'[ladder] {tag} DIED without a result (attempt {j["attempt"]})');continue
    age,run_s=mono_age(j,j['log'])
    if age>STALL_S[j['kind']] or run_s>CAP_S[j['kind']]:
      killpg(j['pid']);j['state']='stalled';r.log(f'[ladder] {tag} KILLED ({"no output %ds"%age if age>STALL_S[j["kind"]] else "over cap %ds"%run_s})')
  dump(f'{r.D}/window_ban.json',wban)
  # dead/stalled jobs get one relaunch with the same params
  for tag,j in list(L['jobs'].items()):
    if j['state'] in('dead','stalled') and j['attempt']<2 and r.phase()!='C' and not j.get('requeued'):
      j['requeued']=True;L.setdefault('requeue',[]).append(tag)

def running(L):return [t for t,j in L['jobs'].items() if j['state']=='running']
def slot_free(L,cap=MAX_JOBS):
  if len(running(L))>=cap or time.time()-L.get('last_launch',0)<LAUNCH_GAP_S:return False
  # an idle ladder may dip into the buffer for one job: otherwise a tight box ships only the emergency plan
  return mem_avail_mb()-(MEM_BUFFER_MB if running(L) else 0)>=MEM_PER_JOB_MB

def search_params(r,L,v,tag,table_name):
  wide=table_name=='wide';left=max(300,r.t_render()-time.time()-25*60)   # leave ~25 min for the gate before phase C
  wb=f'{r.D}/jobs/{tag}.wban.json';shutil.copy(f'{r.D}/window_ban.json',wb)
  return dict(env=v['env'],min=v['min'],max=LEN_HI,beam=v.get('beam',400),verify=v.get('verify',30),dry_budget_s=min(v.get('dry_budget_s',2400),left),
              crate=f'{r.D}/crate_wide.txt' if wide else f'{r.D}/crate_ok.txt',base=f'{r.D}/base_wide.json' if wide else f'{r.D}/base.json',
              table=r.run['table_wide'] if wide else r.run['table'],window_ban=wb,table_name=table_name,
              prev_plans=','.join(shipped_plans()[-5:]),ban=list(L['bans']),out=f'{SRC2}/plan_m{r.n}_{tag}.json')
def repair_params(r,L,c,tag):
  left=max(300,r.t_render()-time.time()-25*60);wide=L.get('widen')=='done'
  wb=f'{r.D}/jobs/{tag}.wban.json';shutil.copy(f'{r.D}/window_ban.json',wb)
  return dict(plan=c['plan'],fails=[f for f in c['fails'] if 'infra_error' not in f['checks']] or c['fails'],min_len=LEN_LO,budget_s=min(2400,left),
              crate=f'{r.D}/crate_wide_repair.txt' if wide else f'{r.D}/crate_repair.txt',table=r.run['table'],window_ban=wb,parent=c['tag'],
              table_name='wide' if wide else 'base',out=f'{SRC2}/plan_m{r.n}_{tag}.json')

def next_job(r,L):
  """the rule-based launch order for the current phase"""
  ph=r.phase()
  for tag in list(L.get('requeue',[])):
    L['requeue'].remove(tag);old=load(L['jobs'][tag]['params']);return tag,L['jobs'][tag]['kind'],old
  if 'quick' not in L['jobs']:return 'quick','search',search_params(r,L,QUICK,'quick','base')
  if ph=='B' and 'widen' not in L:return 'widen',None,None
  # repairs: every gated plan with 1..6 failing blends, near the window, not yet repaired, at most 3 repairs deep
  depth=lambda c:0 if not c.get('parent') else 1+depth(L['cands'].get(c['parent'],{}))
  rep={c.get('parent') for c in L['cands'].values() if c['kind']=='repair'}|{load(j['params'],{}).get('parent') for j in L['jobs'].values() if j['kind']=='repair'}
  rc=sorted([c for t,c in L['cands'].items() if t not in L['rejected'] and not c['ok'] and 1<=c['n_fails']<=6 and (c.get('len_min') or 0)>=LEN_LO-1
             and t not in rep and depth(c)<3],key=rank_key)
  if rc:c=rc[0];return f"{c['tag']}r",'repair',repair_params(r,L,c,f"{c['tag']}r")
  wide=ph=='B' and L.get('widen')=='done'
  crate=f'{r.D}/crate_wide.txt' if wide else f'{r.D}/crate_ok.txt'
  def fp(v):
    return [SEARCH_REV,v['min'],v.get('beam',400),'wide' if wide else 'base',os.path.basename(crate),[[a,b] for a,b in sorted((v.get('env') or {}).items())]]
  def seen(v):
    want=fp(v)
    for t,j in L['jobs'].items():
      if j.get('state') not in ('done','error'): continue
      prev=(load(j['params'],{}) or {}).get('fp')
      if prev==want: return t
    return None
  for _ in range(len(GRID)):
    i=L['grid_i'][ph];rnd=L['rounds'][ph];v=GRID[i]
    tag=f"{ph.lower()}{rnd}v{i}{'w' if wide else ''}"
    L['grid_i'][ph]=(i+1)%len(GRID)
    if L['grid_i'][ph]==0:L['rounds'][ph]+=1
    if seen(v):
      continue
    p=search_params(r,L,v,tag,'wide' if wide else 'base');p['fp']=fp(v);return tag,'search',p
  if not L.get('grid_exhausted'):
    L['grid_exhausted']=True;r.log('[ladder] grid exhausted for this crate/search-rev (no identical re-run); waiting for phase B widen or a gate pass')
  return None

def widen(r,L):
  """phase B: crate + up to 20 vetted library tracks (least used first), then a pair table on the wide crate (a 'table' job)"""
  ok=open(f'{r.D}/crate_ok.txt').read().split();U=usage_counts()
  add=sorted(vetted_pool()-set(ok),key=lambda b:(U.get(b,0),b))[:20]
  if not add:   # nothing vetted left: any analysed, keyed track with a known title
    T=library_titles();add=sorted((eligible()-set(ok))&set(T),key=lambda b:(U.get(b,0),b))[:20]
  wide=ok+add;open(f'{r.D}/crate_wide.txt','w').write('\n'.join(wide)+'\n')
  open(f'{r.D}/crate_wide_repair.txt','w').write('\n'.join(open(f'{r.D}/crate_repair.txt').read().split()+add)+'\n')
  dump(f'{r.D}/base_wide.json',base_entries(wide));T=load(f'{r.D}/titles.json',{});LT=library_titles();T.update({b:LT.get(b,b) for b in add});dump(f'{r.D}/titles.json',T)
  r.run['table_wide']=f'{SRC2}/pair_table_m{r.n}_wide.json';dump(f'{r.D}/run.json',r.run)
  shutil.copy(f'{r.D}/window_ban.json',f'{r.D}/window_ban_wide.json')
  r.log(f'[ladder] WIDEN crate +{len(add)}: {add}')
  launch_job(r,L,'widen','table',dict(crate=f'{r.D}/crate_wide.txt',base=f'{r.D}/base_wide.json',table=r.run['table_wide'],window_ban=f'{r.D}/window_ban_wide.json'))
  L['widen']='running'

def emergency(r,L):
  """phase C with no candidate at all: no time left to gate. Take the newest dry-verified plan any search of this run wrote (its gate was still
  running), else the first table-feasible plan from a search pool; dry it for the length and ship it UNGATED, loudly."""
  sys.path.insert(0,SRC2);cwd=os.getcwd();os.chdir(SRC2)
  try:
    import plan_search as PS
    srcs=[(f,load(f)) for f in sorted(glob.glob(f'{SRC2}/plan_m{r.n}_*.json'),key=os.path.getmtime,reverse=True) if not f.endswith('.pool.json') and 'emergency' not in f]
    for pf in sorted(glob.glob(f'{SRC2}/plan_m{r.n}_*.pool.json'),key=os.path.getmtime):
      pool=load(pf,[])
      if pool:srcs.append((pf,PS.to_plan(pool[0],f'{r.D}/base.json')))
    for src,P in srcs:
      if not P:continue
      out=f'{SRC2}/plan_m{r.n}_emergency.json';dump(out,P);d=PS.dry(P,f'm{r.n}em')
      if d.get('error'):r.log(f'[ladder] emergency candidate {os.path.basename(src)} dry error {d["error"]}');continue
      L['cands']['emergency']=dict(tag='emergency',kind='emergency',parent=os.path.basename(src),table='base',plan=out,len_min=d.get('len_min'),ok=False,
        n_fails=99,sev=999,fails=[dict(i=-1,pair='*>*',checks=['UNGATED'],mix_t='-',msgs=['no gated plan by phase C'])],infra=[],at=iso())
      r.log(f'LOUD [ladder] EMERGENCY: no gated plan by phase C; shipping {os.path.basename(src)} UNGATED ({d.get("len_min")} min, dry all_ok={d.get("all_ok")})');return True
  finally:os.chdir(cwd)
  return False

def st_ladder(r):
  L=r.ladder()
  if L.get('selected') and L['selected'] not in L['rejected']:return True
  L['selected']=None;r.log(f"[ladder] tick loop: phase {r.phase()} (swap {iso(r.t_swap())}, render {iso(r.t_render())}, deadline {r.run['deadline']})")
  while True:
    r.heartbeat();harvest(r,L)
    if L.get('widen')=='running' and L['jobs'].get('widen',{}).get('state')!='running':
      L['widen']='done' if L['jobs']['widen']['state']=='done' else 'failed';r.log(f"[ladder] widen {L['widen']}")
    ph=r.phase();ok=best(L,need_ok=True)
    if ok:
      L['selected']=ok['tag'];r.log(f"[ladder] SELECTED {ok['tag']}: gate pass, {ok['len_min']} min");break
    if ph=='C':
      for t in running(L):
        if t!='quick2':killpg(L['jobs'][t]['pid']);L['jobs'][t]['state']='stopped_phase_c'
      if L.get('widen')=='running':L['widen']='stopped_phase_c';r.log('[ladder] widen stopped by phase C (its table did not finish before the render time)')
      b=best(L)
      if b:
        L['selected']=b['tag'];r.log(f"LOUD [ladder] PHASE C best-effort: {b['tag']} {b['len_min']} min, {b['n_fails']} failing blends (sev {b['sev']})"+('' if in_window(b) else ' OUTSIDE [55,65]'))
        break
      if 'emergency' not in L['cands'] and emergency(r,L):continue
      if 'quick2' not in L['jobs']:launch_job(r,L,'quick2','search',search_params(r,L,dict(QUICK,dry_budget_s=300,verify=2),'quick2','base'))
      if time.time()>r.deadline+3*3600:r.save_ladder(L);r.set_stage('ladder','failed','no plan of any kind 3 h past the deadline');return False
    else:
      # phase B's widen is the phase's point: it does not wait for a job slot (dry run 2026-12-05: 8 long searches held every slot), only for RAM
      if ph=='B' and 'widen' not in L and mem_avail_mb()-MEM_BUFFER_MB>=MEM_PER_JOB_MB:widen(r,L)
      while slot_free(L,int(r.run.get('max_jobs',MAX_JOBS))):   # run.json max_jobs: share the box (DJ-49 Mix 14 runs beside the climb)
        nxt=next_job(r,L)
        if not nxt:break
        tag,kind,params=nxt
        if tag=='widen':widen(r,L);continue
        launch_job(r,L,tag,kind,params)
    r.save_ladder(L);time.sleep(20)
  r.save_ladder(L);c=L['cands'][L['selected']]
  shutil.copy(c['plan'],f'{r.D}/plan_selected.json')
  r.set_stage('ladder','done',f"{c['tag']} {c['len_min']} min, {'gate pass' if c['ok'] else str(c['n_fails'])+' failing blends'}");return True

def reject(r,tag,why):
  L=r.ladder();L['rejected'][tag]=why;L['selected']=None;r.save_ladder(L);r.log(f'LOUD [ladder] rejected {tag}: {why}')
  for st in('ladder','render','tests'):r.set_stage(st,'pending')

# ---------------- ML (joint picker) stage: run.json 'ml' (DJ-49 post-climb, t820u) ----------------
# The ladder's selected plan gives the track order; the joint picker (JOINT_PICKER as shipped, no default fallback) chooses every blend with
# the pack named in the PORT file, then gate -> quota -> gate -> final. Time-capped: at chain_until the checkpointed decisions go to 'final'
# best-effort (LOUD); if no ML plan exists at all, the default-engine ladder plan renders (LOUD, reported). Never silent.
def ml_env(r):
  P=load(r.run['ml']['port'],{}) or {};e={}
  if P.get('joint_pack'):e['JOINT_PACK']=P['joint_pack']
  if P.get('band_eq_pack'):e['WK_BAND_EQ_PACK']=P['band_eq_pack']
  return e
def use_ml(r):
  n=r.status()['notes'].get('ml') or {}
  return bool(r.run.get('ml') and r.stage('ml')=='done' and n.get('plan') and not n.get('fallback') and os.path.exists(n['plan']))
def st_ml(r):
  M=r.run.get('ml')
  if not M:r.set_stage('ml','skipped','not an ML run');return True
  S=r.status();note=S['notes'].setdefault('ml',{})
  port_by=parse_et(M['port_wait_until']);r.log(f"[ml] waiting for {M['port']} (until {M['port_wait_until']})")
  while not os.path.exists(M['port']) and time.time()<port_by:r.heartbeat();time.sleep(30)
  P=load(M['port'],{}) or {}
  if not P.get('joint_pack') and M.get('interim'):   # no final PORT by the wait limit: the baseline's own port (hc2-post writes PORT_INTERIM.json at start)
    P=load(M['interim'],{}) or {}
    if P.get('joint_pack'):
      r.log(f"LOUD [ml] no final port by {M['port_wait_until']}: using the INTERIM (baseline) port {P['joint_pack']}")
      M['port']=M['interim'];dump(f'{r.D}/run.json',r.run)
  if not P.get('joint_pack'):
    r.log(f"LOUD [ml] no port by {M['port_wait_until']}: the ML picker runs with the live pack (joint_pack_v24lb_pro, pack_v4)")
    note['pack']='LIVE joint_pack_v24lb_pro (no climb port arrived in time)'
  else:note['pack']=P['joint_pack'];note['band_eq']=P.get('band_eq_pack');note['port']=P
  S['notes']['ml']=note;dump(f'{r.D}/STATUS.json',S)
  env=ml_env(r);until=parse_et(M['chain_until']);G=str(M.get('gain',9.0));J=str(M.get('jobs',3))
  base,plan,dec,out=f'{r.D}/plan_selected.json',f'{r.D}/plan_ml0.json',f'{r.D}/ml_dec.json',f'{r.D}/plan_ml.json'
  jp=lambda *a:[f'{WK}/run_env.sh','bash','-c',f'cd {SRC2} && exec python3 joint_plan.py '+' '.join(a)]
  left=lambda:int(max(60,until-time.time()))
  def dry_len(p):
    o=f'{p}.len.json';rc=r.run_stage('ml_len',[f'{WK}/run_env.sh',sys.executable,f'{WK}/ml_dry_len.py',p,o],timeout=1200,stall=900,env=env)
    return (load(o,{}) or {}).get('len_min') if rc==0 else None
  def trim(src,dst):   # drop the last track (its blend goes with it); every earlier blend is unchanged
    P=load(src);P=P[:-1];P[-1].pop('out_win',None);P[-1].pop('inject',None);P[-1].pop('engine_window_exception',None);dump(dst,P);return P
  if not os.path.exists(dec):
    base_ml=f'{r.D}/plan_ml_base.json';shutil.copy(base,base_ml)
    for k in range(6):   # ML blends are often shorter than the engine's (Mix 13 rehearsal: 59.6 -> 65.1 min): trim the base until the ML plan fits
      rc=r.run_stage('ml_plan',jp('plan',base_ml,plan,dec),timeout=min(3600,left()),stall=1800,env=env)
      if rc or not os.path.exists(plan):return ml_fallback(r,f'joint_plan plan rc={rc}')
      m=dry_len(plan);r.log(f'[ml] plan {k}: {m} min, {len(load(plan))} tracks')
      if m is None or m<=LEN_HI or len(load(plan))<=12:break
      trim(base_ml,base_ml);os.remove(dec)
    note['plan_len_min']=m
  steps=[('gate',G,J),('quota',G,J),('gate',G,J)];res=[]
  for k,(c,*a) in enumerate(steps):
    if time.time()>=until:res.append((c,'skipped: chain_until'));continue
    rc=r.run_stage(f'ml_{c}{k}',jp(c,plan,dec,*a),timeout=left(),stall=2400,env=env);res.append((c,rc))
    if c=='gate' and rc==4:r.log(f'LOUD [ml] gate {k}: ALL_VETOED blend (rc 4)');break
  rc=r.run_stage('ml_final',jp('final',plan,dec,out),timeout=900,stall=600,env=env)
  if rc or not os.path.exists(out):return ml_fallback(r,f'final rc={rc} after {res}')
  for k in range(4):
    m=dry_len(out);r.log(f'[ml] final plan: {m} min')
    if m is None or m<=LEN_HI or len(load(out))<=12:break
    trim(out,out);note.setdefault('trimmed_after_gate',0);note['trimmed_after_gate']+=1
  note['final_len_min']=m
  if m is not None and m<LEN_LO:r.log(f'LOUD [ml] ML plan {m} min is below {LEN_LO}')
  clean=all(x[1]==0 for x in res) and len(res)==3
  note.update(chain=res,clean=clean,plan=out);S=r.status();S['notes']['ml']=note;dump(f'{r.D}/STATUS.json',S)
  r.set_stage('ml','done',('ML plan, gate clean' if clean else f'LOUD: ML plan best-effort {res}')+f" pack {note['pack']}");return True
def ml_fallback(r,why):
  r.log(f'LOUD [ml] FALLBACK to the default-engine ladder plan: {why}')
  S=r.status();S['notes'].setdefault('ml',{})['fallback']=why;dump(f'{r.D}/STATUS.json',S)
  r.set_stage('ml','done',f'LOUD FALLBACK: no ML plan ({why}); rendering the default-engine ladder plan');return True

def st_render(r):
  L=r.ladder();tag=L['selected']
  ml=use_ml(r)
  rc=r.run_stage('render',[f'{WK}/run_env.sh','bash',f'{WK}/render.sh',str(r.n),f'{r.D}/plan_ml.json' if ml else f'{r.D}/plan_selected.json'],timeout=3600,stall=1200,
                 env=ml_env(r) if ml else None)
  if rc and ml:   # an ML plan that does not render goes to the default-engine plan, loudly (never silently)
    S=r.status();S['notes']['ml']['fallback']=f'ML plan render rc={rc}';dump(f'{r.D}/STATUS.json',S)
    r.log(f'LOUD [ml] FALLBACK: the ML plan failed to render (rc={rc}); rendering the default-engine ladder plan');return 'retry'
  if rc:reject(r,tag,f'render rc={rc}');return 'retry'
  M=load(f'{SRC2}/mix{r.n}_meta.json');m=M['len_sec']/60
  r.set_stage('render','done',f'{tag}: {m:.2f} min, {len(M["plan"])} tracks'+('' if LEN_LO<=m<=LEN_HI else ' LOUD: outside [55,65]'));return True

def st_tests(r):
  L=r.ladder();tag=L['selected']
  # in phase C the tests may not eat the deadline: whatever they have not finished 15 min before it, the mix ships without (loudly)
  to=5400 if r.phase()!='C' else int(max(600,min(5400,r.deadline-time.time()-900)))
  if os.path.exists(f'{r.D}/qa_result.json'):os.remove(f'{r.D}/qa_result.json')
  rc=r.run_stage('tests',[f'{WK}/run_env.sh','bash',f'{WK}/tests.sh',str(r.n),r.D],timeout=to,stall=2400,env=ml_env(r) if use_ml(r) else None)
  Q=load(f'{r.D}/qa_result.json',{})
  if rc==0:r.set_stage('tests','done','release-clean'+(f" (known non-mix: {Q['known_nonmix']})" if Q.get('known_nonmix') else ''));return True
  if not Q:   # the harness broke or ran out of time: once more if there is time, else ship loudly
    if not r.run.get('tests_retry') and r.phase()!='C':r.run['tests_retry']=1;dump(f'{r.D}/run.json',r.run);return 'again'
    r.set_stage('tests','done',f'LOUD: release tests did not finish (rc={rc}); shipping untested (deliver something)');return True
  if r.phase()!='C' and not r.run.get('ml'):reject(r,tag,f"release tests failed before phase C: {[f['check'] for f in Q.get('guardrail_fails',[])]} {Q.get('mix_fails')}");return 'retry'
  r.set_stage('tests','done',f"LOUD: shipping with release failures {[f['check'] for f in Q.get('guardrail_fails',[])]} {Q.get('mix_fails')} (phase C: deliver something)");return True

def report_md(r):
  L=r.ladder();c=L['cands'][L['selected']];Q=load(f'{r.D}/qa_result.json',{});M=load(f'{SRC2}/mix{r.n}_meta.json',{})
  T=load(f'{r.D}/titles.json',{});clean=c['ok'] and Q.get('clean')
  if r.run.get('ml'):return report_ml(r,L,c,Q,M,T)
  out=[f"# Mix {r.n} - {'CLEAN' if clean else 'BEST-EFFORT (failures below)'}",'',f"plan {c['tag']} ({c['kind']}), {M.get('len_sec',0)/60:.2f} min, {len(M.get('plan',[]))} tracks, phase at selection {r.phase(parse_et(c['at']))}",
       f"Drive: {open(r.D+'/drive.link').read().strip() if os.path.exists(r.D+'/drive.link') else '(pending)'}",'']
  if c['fails']:
    out+=['## Blends that failed the clip gate','']+[f"- {f['mix_t']}  {T.get(f['pair'].split('>')[0],f['pair'].split('>')[0])} -> {T.get(f['pair'].split('>')[1],f['pair'].split('>')[1])}: {', '.join(f['checks'][:6])}" for f in c['fails']]+['']
  if Q and not Q.get('clean'):
    out+=['## Release test failures','']+[f"- guardrail {f['check']} @ {f.get('t')}: {f.get('msg','')[:120]}" for f in Q.get('guardrail_fails',[])]+[f'- pytest {t}' for t in Q.get('mix_fails',[])]+['']
  out+=['## Ladder','',f"candidates {len(L['cands'])}, jobs {len(L['jobs'])}, rejected {L['rejected']}, widen {L.get('widen','no')}"]
  return '\n'.join(out)+'\n',clean,c,Q

def report_ml(r,L,c,Q,M,T):
  n=r.status()['notes'].get('ml') or {};ml=use_ml(r);P=load(r.run['ml']['port'],{}) or {}
  clean=bool(ml and n.get('clean') and Q.get('clean'))
  eng='ML (joint) picker, pack '+str(n.get('pack')) if ml else f"DEFAULT ENGINE (LOUD fallback: {n.get('fallback')})"
  out=[f"# {r.run.get('title',f'Mix {r.n}')} - {'CLEAN' if clean else 'BEST-EFFORT (details below)'}",'',
       f"engine: {eng}",f"curves: {P.get('band_eq_pack','pack_v4 (live)')} ({P.get('curves','')})",
       f"{M.get('len_sec',0)/60:.2f} min, {len(M.get('plan',[]))} tracks; track order from ladder plan {c['tag']}",
       f"Drive: {open(r.D+'/drive.link').read().strip() if os.path.exists(r.D+'/drive.link') else '(pending)'}",'',
       '## Climb verdict (fresh set)','',json.dumps(P.get('verdict','pending'))[:1500],'']
  if ml:out+=['## ML chain','',f"steps {n.get('chain')}",'']
  if Q and not Q.get('clean'):
    out+=['## Release test failures','']+[f"- guardrail {f['check']} @ {f.get('t')}: {f.get('msg','')[:120]}" for f in Q.get('guardrail_fails',[])]+[f'- pytest {t}' for t in Q.get('mix_fails',[])]+['']
  return '\n'.join(out)+'\n',clean,c,Q

def st_report(r):
  txt,clean,c,Q=report_md(r);open(f'{r.D}/REPORT.md','w').write(txt);r.log('REPORT\n'+txt)
  if not clean:
    body=txt+f"\n\nFiled automatically by weekly/wk.py (deadline ladder). Plan: `{os.path.relpath(c['plan'],R)}`; gate details in `deliver/{r.n}/jobs/{c['tag']}.result.json`."
    nrel=len(Q.get('guardrail_fails',[]))+len(Q.get('mix_fails',[]))
    title=(f"Mix {r.n} (ML) shipped best-effort: {'ML picker' if use_ml(r) else 'default-engine FALLBACK'}, release fails {nrel}" if r.run.get('ml')
           else f"Mix {r.n} shipped best-effort: {c['n_fails']} failing blends, release fails {nrel}")
    url=r.file_issue(title,body)
    S=r.status();S['notes']['issue']=url;dump(f'{r.D}/STATUS.json',S)
  r.notify('audio',f"Mix {r.n} audio delivered ({'clean' if clean else 'BEST-EFFORT'}): {open(r.D+'/drive.link').read().strip()}\n"+txt)
  if not r.run.get('sim'):
    with open(f'{WK}/shipped_plans.txt','a') as f:f.write(f"{r.D}/{'plan_ml.json' if use_ml(r) else 'plan_selected.json'}\n")
  r.set_stage('report','done','clean' if clean else 'best-effort, issue filed');return True

def st_simple(r,name,cmd,timeout,stall,tries=3,env=None):
  for k in range(tries):
    rc=r.run_stage(name,cmd,timeout,stall,env=env)
    if rc==0:r.set_stage(name,'done');return True
    r.log(f'[{name}] rc={rc} attempt {k+1}/{tries}');time.sleep(60*(k+1))
  r.set_stage(name,'failed',f'rc={rc} after {tries} attempts - see logs/{name}.log');return False

def drive(n,until=None):
  r=Run(n);lk=open(f'{r.D}/driver.lock','w')
  try:fcntl.flock(lk,fcntl.LOCK_EX|fcntl.LOCK_NB)
  except OSError:print('driver already running');return 0
  open(f'{r.D}/driver.pid','w').write(str(os.getpid()));r.heartbeat();r.log(f'=== driver start pid={os.getpid()} until={until} mem_avail={mem_avail_mb()}MB')
  dl=f'{r.D}/mix{r.n}-128k.mp3'
  while True:
    st=next((s for s in STAGES if r.stage(s) not in('done','skipped')),None)
    if st is None or (until and STAGES.index(st)>STAGES.index(until)):break
    if r.run.get('sim') and st in SIM_SKIP:r.set_stage(st,'skipped','sim run');continue
    if st in r.run.get('skip',[]):r.set_stage(st,'skipped','run.json skip');continue
    if st=='crate':ok=st_crate(r)
    elif st=='fetch':ok=st_fetch(r)
    elif st=='preflight':ok=st_preflight(r)
    elif st=='table':ok=st_table(r)
    elif st=='ladder':ok=st_ladder(r)
    elif st=='ml':ok=st_ml(r)
    elif st=='render':ok=st_render(r)
    elif st=='tests':ok=st_tests(r)
    elif st=='deliver_audio':
      ok=st_simple(r,'deliver_audio',['bash',f'{WK}/deliver.sh',str(r.n),r.D,f'{r.D}/titles.json'],3600,1800,tries=10,
                   env=dict(DRIVE_DIR='DJ Listen/weekly-dryrun') if r.run.get('sim') else ({k:v for k,v in (('DRIVE_DIR',r.run.get('drive_dir')),('DRIVE_TITLE',r.run.get('title'))) if v} or None))
    elif st=='report':ok=st_report(r)
    elif st=='icloud':ok=st_simple(r,'icloud',['bash',f'{WK}/icloud.sh',str(r.n),r.D],1800,900,tries=6) or True
    elif st=='backup':ok=st_simple(r,'backup',['bash','/workspace/backup_mixer_to_git.sh'],1800,900) or True
    elif st=='visuals':ok=st_simple(r,'visuals',['bash',f'{WK}/visuals.sh',str(r.n),r.D],6*3600,3600,tries=2)
    elif st=='youtube':
      ok=st_simple(r,'youtube',['bash',f'{WK}/youtube.sh',str(r.n),r.D],3*3600,3600,tries=2) if r.stage('visuals')=='done' else (r.set_stage('youtube','skipped','no video') or True)
    if ok in('retry','again'):continue
    if ok is False:
      if st=='visuals':r.set_stage('youtube','skipped','visuals failed');continue
      r.notify('stop',f'Mix {r.n} chain STOP at {st}: {r.status()["stages"][st].get("note")}');return 1
  if until is None:
    for f in(f'{SRC2}/mix{r.n}_raw.wav',):
      if os.path.exists(f):os.remove(f)
    if r.stage('visuals') in('done','skipped') and os.path.exists(f'{SRC2}/mix{r.n}_master.wav'):os.remove(f'{SRC2}/mix{r.n}_master.wav')
    r.run['state']='complete';dump(f'{r.D}/run.json',r.run)
  r.log(f'=== driver end until={until}');return 0

# ---------------- launch / watchdog / daemon ----------------
def driver_alive(r):
  try:
    with open(f'{r.D}/driver.lock','a') as lk:fcntl.flock(lk,fcntl.LOCK_EX|fcntl.LOCK_NB);fcntl.flock(lk,fcntl.LOCK_UN);return False
  except OSError:return True
def launch(n,until=None):
  r=Run(n)
  if driver_alive(r):print(f'mix {n} driver alive');return
  job=f"weekly{n}{'-'+until if until else ''}"
  cmd=f"cd {R} && setsid nohup bash jobs/runjob.sh {job} python3 {WK}/wk.py drive {n}{' --until '+until if until else ''} </dev/null >/dev/null 2>&1 &"
  if r.run.get('sim'):cmd=f"cd {R} && setsid nohup python3 {WK}/wk.py drive {n}{' --until '+until if until else ''} </dev/null >>{r.D}/logs/driver.out 2>&1 &"
  subprocess.run(['bash','-c',cmd]);r.log(f'launched driver ({job})')

def watchdog():
  for rf in sorted(glob.glob(f'{R}/deliver/*/run.json')):
    run=load(rf,{})
    if run.get('state')=='complete' or 'deadline' not in run:continue
    r=Run(run['n']);now=time.time();start=parse_et(run['start'])
    hm=load(f'{r.D}/heartbeat.mono',{});hb_age=time.monotonic()-hm['mono'] if hm.get('boot')==boot_id() and 'mono' in hm else 0   # unknown clock (old heartbeat / reboot): do not kill
    if driver_alive(r):
      if hb_age>HB_STALE_S:
        pid=open(f'{r.D}/driver.pid').read().strip();r.log(f'WATCHDOG: driver pid {pid} heartbeat {hb_age:.0f}s (monotonic) old - killing and relaunching');killpg(pid);time.sleep(5);launch(r.n)
    elif now>=start:
      if r.status()['stages'].get('preflight',{}).get('state')=='failed' and run.get('preflight_fail_seen'):pass
      else:r.log('WATCHDOG: driver not running - relaunching');launch(r.n)
    if now>r.deadline and not os.path.exists(f'{r.D}/.drive') and not run.get('late_notified'):
      run['late_notified']=iso();dump(rf,run);r.notify('late',f'Mix {r.n} audio NOT delivered at the deadline {run["deadline"]}; stages {dict((k,v["state"]) for k,v in r.status()["stages"].items())}')

def next_n():
  ns=[int(os.path.basename(d)) for d in glob.glob(f'{R}/deliver/*') if os.path.basename(d).isdigit() and int(os.path.basename(d))<9000 and (os.path.exists(f'{d}/.drive') or os.path.exists(f'{d}/run.json'))]
  return max(ns)+1 if ns else 1
def schedule():
  """Friday 18:30 ET: create the week's run (deadline Saturday 06:00, start Friday 20:30) and launch its preflight; the watchdog starts the
  full driver at 20:30."""
  t=et()
  if t.weekday()==4 and (t.hour,t.minute)>=(18,30):sat=(t+datetime.timedelta(days=1)).date()
  elif t.weekday()==5 and t.hour<6:sat=t.date()
  else:return
  dl=datetime.datetime.combine(sat,datetime.time(6,0),ET)
  for rf in glob.glob(f'{R}/deliver/*/run.json'):
    if load(rf,{}).get('deadline')==dl.isoformat():return
  n=next_n();init(n,dl.isoformat(),(dl-datetime.timedelta(hours=9,minutes=30)).isoformat())
  launch(n,until='table')
def daemon():
  lk=open(f'{WK}/daemon.lock','w')
  try:fcntl.flock(lk,fcntl.LOCK_EX|fcntl.LOCK_NB)
  except OSError:print('daemon already running');return
  open(f'{WK}/daemon.pid','w').write(str(os.getpid()))
  while True:
    try:schedule();watchdog()
    except Exception as e:print(iso(),'daemon pass error',repr(e),flush=True)
    open(f'{WK}/daemon.heartbeat','w').write(iso());time.sleep(120)
def ensure():
  lk=open(f'{WK}/daemon.lock','a')
  try:fcntl.flock(lk,fcntl.LOCK_EX|fcntl.LOCK_NB);fcntl.flock(lk,fcntl.LOCK_UN)
  except OSError:print('daemon running');return
  subprocess.run(['bash','-c',f'setsid nohup python3 {WK}/wk.py daemon </dev/null >>{WK}/daemon.log 2>&1 &']);print('daemon started')

def init(n,deadline,start=None,crate=None,titles=None,sim=False,swap_s=SWAP_S,render_s=RENDER_S):
  D=ddir(n);os.makedirs(D,exist_ok=True)
  if os.path.exists(f'{D}/run.json'):sys.exit(f'run {n} exists')
  run=dict(n=int(n),title=f'DJ Grok Bot - Mix {n}',created=iso(),start=start or iso(),deadline=deadline,swap_s=swap_s,render_s=render_s,sim=sim,
           table=f'{SRC2}/pair_table_m{n}.json',state='open')
  if crate:shutil.copy(crate,f'{D}/crate.txt')
  if titles:shutil.copy(titles,f'{D}/titles.json')
  dump(f'{D}/run.json',run);print(json.dumps(run,indent=1))

def status(n):
  r=Run(n);S=r.status();L=r.ladder()
  print(f"Mix {n}: phase {r.phase()} deadline {r.run['deadline']} driver {'alive' if driver_alive(r) else 'not running'}")
  for k in STAGES:print(f"  {k:14s} {S['stages'].get(k,{}).get('state','pending'):8s} {S['stages'].get(k,{}).get('note','')}")
  for t,j in L['jobs'].items():c=L['cands'].get(t);print(f"  job {t:10s} {j['kind']:7s} {j['state']:8s}"+(f" {c['len_min']} min ok={c['ok']} fails={c['n_fails']} sev={c['sev']}" if c else ''))
  b=best(L);print('  best:',b and (b['tag'],b['len_min'],b['ok'],b['n_fails']),'selected:',L.get('selected'))

if __name__=='__main__':
  a=sys.argv;opt=lambda k,d=None:a[a.index(k)+1] if k in a else d
  if len(a)<2:sys.exit(__doc__)
  c=a[1]
  if c=='init':init(int(a[2]),opt('--deadline'),opt('--start'),opt('--crate'),opt('--titles'),'--sim' in a,
                    int(float(opt('--swap-min',SWAP_S/60))*60),int(float(opt('--render-min',RENDER_S/60))*60))
  elif c=='launch':launch(int(a[2]),opt('--until'))
  elif c=='drive':sys.exit(drive(int(a[2]),opt('--until')))
  elif c=='preflight':launch(int(a[2]),'table')
  elif c=='watchdog':watchdog()
  elif c=='daemon':daemon()
  elif c=='ensure':ensure()
  elif c=='status':status(int(a[2]))
  else:sys.exit(__doc__)

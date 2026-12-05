#!/usr/bin/env python3
"""One weekly-ladder job (run only through weekly/run_env.sh, so the live env is in THIS process).
usage: job.py <kind> <params.json>   kinds: table | search | repair | gate
Each job writes params['result'] (JSON) as its last act; the driver (wk.py) reads only that file. Exit 0 = the job ran (the plan may still
have gate fails; those are data), non-zero = the job itself broke (driver logs it loudly and requeues once)."""
import json,os,sys,time,subprocess,glob
R='/workspace/mixes';SRC2=f'{R}/src2';WK=f'{R}/weekly'
sys.path.insert(0,SRC2);sys.path.insert(0,f'{R}/src/tests');os.chdir(SRC2)

def need_env():
  """the Mix 13 env bug, closed structurally: every job refuses to run without the live env loaded in its own process"""
  bad=[k for k,v in dict(WK_ENV='live-v1',FADE='tail',GATE_ALIGN_GUARD_MS='0',MASTER_TP_TARGET='-1.2').items() if os.environ.get(k)!=v]
  if not os.environ.get('NUDGE'):bad.append('NUDGE')
  if 'pack_v4' not in os.environ.get('BAND_EQ_PACK',''):bad.append('BAND_EQ_PACK!=pack_v4')
  for k in('LATE_IN_BASS','BAND_EQ_LATE_IN_BASS','TAIL_SHY_LEGACY'):
    if os.environ.get(k):bad.append(f'{k} set')
  if bad:sys.exit(f'job.py: live env not loaded in this process ({bad}); run through weekly/run_env.sh')

def dump(path,obj):
  tmp=f'{path}.tmp{os.getpid()}';json.dump(obj,open(tmp,'w'),indent=1,default=str);os.replace(tmp,path)

def gate(plan,tag,jobs=1):
  """real-audio clip gate (blend_gate, the same gate Mix 12/13 shipped through) on a plan file -> dict(ok,len_min,fails,...)"""
  import blend_gate as BG
  P=json.load(open(plan));f=os.path.join(SRC2,f'_bg_{tag}_plan.json');json.dump(P,open(f,'w'))
  try:M=BG.dry_meta(f,tag)
  finally:
    for x in(f,os.path.join(SRC2,f'_bg_{tag}_dry_meta.json')):
      if os.path.exists(x):os.remove(x)
  RS=BG.gate_plan(M,9.0,os.environ.get('NUDGE'),jobs=jobs,log=lambda r:None)
  fails=[];infra=[]
  for i,r in sorted(RS.items()):
    ch=[x['check'] for x in r.get('blend_fails') or []]
    print(i,r['a'],'>',r['b'],'@',r['mix_t'],'PASS' if r['ok'] else 'FAIL',ch,[x['check'] for x in r.get('mix_level') or []],flush=True)
    if not r['ok']:fails.append(dict(i=i,pair=f"{r['a']}>{r['b']}",checks=ch,mix_t=r['mix_t'],msgs=[x.get('msg','')[:160] for x in r.get('blend_fails') or []]))
    if r.get('infra_error'):infra.append(dict(i=i,pair=f"{r['a']}>{r['b']}",err=r['infra_error']))
  return dict(ok=not fails,len_min=round(M['len_sec']/60,2),n_blends=len(RS),n_tracks=len(P),fails=fails,infra=infra)

def plan_tracks_in(plan,crate_file):
  cr=set(open(crate_file).read().split());off=[p['id'] for p in json.load(open(plan)) if p['id'] not in cr]
  return off

def run(cmd,env=None,timeout=None):
  print('$',' '.join(cmd),flush=True)
  return subprocess.run(cmd,env={**os.environ,**(env or {})},timeout=timeout).returncode

def k_table(p):
  env=dict(CRATE_FILE=p['crate'],PAIR_TABLE=p['table'],TABLE_K='40')
  os.environ.update(env)
  # plan_search's table() is keyed (scorer env, code, crate, anchors): a matching cached table returns at once, anything else is rebuilt here,
  # once, before the parallel searches start (they would otherwise each rebuild it and overwrite one another)
  rc=run([sys.executable,'-u','plan_search.py','table','--base',p['base']],env)
  if rc:return dict(error=f'table rc={rc}')
  # planner vetoes (Mix 12 late in_bass / opening lows hole) + every window a real test proved bad in earlier mixes
  rc=run([sys.executable,'-u',f'{R}/mix12/veto_windows.py',p['table'],p['window_ban']],env)
  if rc:return dict(error=f'veto_windows rc={rc}')
  a=json.load(open(p['window_ban']));b=json.load(open(f'{WK}/window_ban_base.json'))
  for k,v in b.items():
    l=a.setdefault(k,[]);[l.append(w) for w in v if w not in l]
  dump(p['window_ban'],a)
  T=json.load(open(p['table']))
  return dict(ok=True,tracks=len(T['tracks']),built_s=T.get('built_s'),window_ban_pairs=len(a))

def k_search(p):
  env={k:str(v) for k,v in p['env'].items()}
  env.update(CRATE_FILE=p['crate'],PAIR_TABLE=p['table'],SEESAW_BANFILE=p['window_ban'],PS_TAG=p['tag'],NPAR=str(p.get('npar',1)),
             PREV_PLANS=p['prev_plans'],DRY_BUDGET_S=str(int(p['dry_budget_s'])),OMP_NUM_THREADS='1')
  os.environ.update(env)
  out=p['out']
  if os.path.exists(out):os.remove(out)   # (#67) a stale plan must never pass for this search's result
  cmd=[sys.executable,'-u','plan_search.py','search','--base',p['base'],'--out',out,'--min',str(p['min']),'--max',str(p['max']),'--open-any',
       '--verify',str(p.get('verify',30)),'--beam',str(p.get('beam',400))]
  if p.get('ban'):cmd+=['--ban',','.join(p['ban'])]
  rc=run(cmd,env)
  if not os.path.exists(out):return dict(infeasible=True,search_rc=rc)
  off=plan_tracks_in(out,p['crate'])
  if off:return dict(error=f'plan tracks outside crate: {off}')
  g=gate(out,p['tag'],p.get('pfw',1));g.update(plan=out);return g

def k_repair(p):
  import repair as RP
  cul=','.join(f"{f['pair']}:{RP.TEST_CODES.get(f['checks'][0],f['checks'][0]) if f['checks'] else 'audio'}" for f in p['fails'])
  env=dict(CRATE_FILE=p['crate'],PAIR_TABLE=p['table'],SEESAW_BANFILE=p['window_ban'],BLEND_AUDIO_GATE='1',FORCE_AUDIO_IF_SHORT='1',
           MIN_LEN=str(p['min_len']),OMP_NUM_THREADS='1',PS_TAG=p['tag'])
  os.environ.update(env);out=p['out']
  if os.path.exists(out):os.remove(out)
  t0=time.time()
  rc=run([sys.executable,'-u','repair.py','--plan',p['plan'],'--out',out,'--culprit',cul,'--budget-s',str(int(p['budget_s'])),'--max-dry',str(p.get('max_dry',60)),
          '--table',p['table'],'--crate',p['crate'],'--tag',p['tag']],env)
  # a partial repair (some culprits fixed, each fix proved on the clip gate, MIN_LEN held) is still progress: gate whatever it wrote
  if not os.path.exists(out) or os.path.getmtime(out)<t0:return dict(no_plan=True,repair_rc=rc)
  g=gate(out,p['tag'],p.get('pfw',1));g.update(plan=out,repair_rc=rc);return g

def k_gate(p):
  g=gate(p['plan'],p['tag'],p.get('pfw',1));g.update(plan=p['plan']);return g

if __name__=='__main__':
  need_env()
  kind,pf=sys.argv[1],sys.argv[2];p=json.load(open(pf))
  t0=time.time()
  try:res=dict(table=k_table,search=k_search,repair=k_repair,gate=k_gate)[kind](p)
  except Exception as e:
    import traceback;traceback.print_exc();res=dict(error=f'{type(e).__name__}: {e}')
  res.update(kind=kind,tag=p.get('tag'),secs=round(time.time()-t0,1),finished=time.strftime('%Y-%m-%dT%H:%M:%S%z'))
  dump(p['result'],res);print('RESULT',json.dumps(res)[:2000],flush=True)
  sys.exit(1 if res.get('error') else 0)

import json,os,sys,subprocess
sys.path.insert(0,'/workspace/mixes/src2');os.chdir('/workspace/mixes/src2')
import blend_gate as BG
if len(sys.argv)>1 and sys.argv[1]=='_rows':
  name=sys.argv[2];sys.path[:0]=['/workspace/mixes/src2','/workspace/mixes/src/tests','/workspace/mixes/src/build_qa']
  import checks as C
  R=C.bar_alignment_report()
  print('@@ROWS@@'+json.dumps([r for r in R if r.get('kind')!='interdeck'],default=str));sys.exit()
plan='/workspace/mixes/deliver/9014/plan_selected.json'
json.dump(json.load(open(plan)),open('_bg_rowsdbg_plan.json','w'))
M=BG.dry_meta('_bg_rowsdbg_plan.json','rowsdbg');os.remove('_bg_rowsdbg_plan.json')
nudge=os.environ['NUDGE']
for i in map(int,sys.argv[1].split(',')):
  r=BG.gate_blend(M,i,9.0,nudge,False,keep=True) if 'keep' in BG.gate_blend.__code__.co_varnames else None
  name=f"{BG.CLIPS}/bg_{r['key']}_p{os.getpid()}_c"
  env=dict(os.environ,MIX_SRC=BG.HERE,MIX_NAME=name,MIX_WAV=f'{BG.HERE}/{name}_master.wav',MIX_MP3=f'{BG.HERE}/{name}.mp3',MIX_DIAG='0',GATE_ALIGN_GUARD_MS='0')
  p=subprocess.run([sys.executable,os.path.abspath(__file__),'_rows',name],capture_output=True,text=True,env=env,cwd=BG.HERE)
  rows=json.loads([l for l in p.stdout.splitlines() if l.startswith('@@ROWS@@')][-1][8:])
  print('blend',i,r['a'],r['b'],r['ok'])
  for x in rows:print(' ',x['bar'],x['deck'],'lag_0',x['lag_0'],'corr_0',x['corr_0'],'tail',x['tail'],'beat_off',x['beat_off'])

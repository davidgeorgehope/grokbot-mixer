import json,os,sys,copy,subprocess,shutil
import numpy as np
sys.path.insert(0,'/workspace/mixes/src2');os.chdir('/workspace/mixes/src2')
import blend_gate as BG
OUT='/workspace/mixes/deliver/mix11_ml';NUD='nudge08_r9c.json'
p=json.load(open('plan_mix11_b.json'));i=[k for k,x in enumerate(p) if x['id']=='cb2sbJ-ii-I'][0]
p[i]['out_win']=['n',224,None,32,16]   # gate-passing exit for Memory Lane > Lilies (exposes the breakdown solo)
json.dump(p,open('_ml_plan.json','w'));M=BG.dry_meta('_ml_plan.json','ml')
ti=[k for k,t in enumerate(M['trans']) if t['a']=='cb2sbJ-ii-I'][0]
B=M['bar_sec'];dk=[d for d in M['decks'] if d['id']=='cb2sbJ-ii-I'][0]
def bar_of_src(src):
  for j,(s,*_) in enumerate(dk['full_map']):
    if s==src:return dk['start_bar']+j
print('blend idx in',ti-1,'out',ti,'Memory Lane deck bars',dk['start_bar'],dk['end_bar'],flush=True)
clips={}
# B = blend IN (N4mz > Memory Lane), A = blend OUT (Memory Lane > Lilies), C = Memory Lane alone through its breakdown
for lab,idx in (('B',ti-1),('A',ti)):
  name=f'_ml_{lab}';BG.render_clip(M,idx,9.0,NUD,name);clips[lab]=name+'_master.wav';print(lab,'rendered',flush=True)
s0=int(bar_of_src(116));s1=int(bar_of_src(164))
orig=BG.clip_bounds;BG.clip_bounds=lambda M_,i_,pre=0,post=0:(s0,s1)
# a clip meta of the OUT blend index, bounds forced to Memory Lane's solo stretch (exit blend starts later, so only one deck sounds)
BG.render_clip(M,ti,9.0,NUD,'_ml_C');BG.clip_bounds=orig;clips['C']='_ml_C_master.wav'
for lab,f in clips.items():
  o=f'{OUT}/clip_{lab}.mp3'
  subprocess.run(['ffmpeg','-loglevel','error','-y','-i',f,'-af','loudnorm=I=-16:TP=-1.5:LRA=11','-ar','44100','-c:a','libmp3lame','-b:a','128k',o],check=True)
  print(o,os.path.getsize(o)//1024,'KB',flush=True)
for k in ('_ml_A','_ml_B','_ml_C'):
  for s in ('_raw.wav','_master.wav','.mp3','_meta.json'):
    try:os.remove(k+s)
    except OSError:pass
json.dump(M,open('_ml_meta.json','w'))
subprocess.run([sys.executable,'blend_diag.py','--meta','_ml_meta.json','--out',OUT+'/diag','--blends',f'{ti-1},{ti}'])
os.remove('_ml_plan.json')

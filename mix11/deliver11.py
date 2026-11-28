#!/usr/bin/env python3
"""Mix 11 delivery (on all-pass only): tracklist, 128k + 48k chat copies, per-blend diagnostics,
Drive 'DJ Mixes Archive/mix11' (copy only, no public links) and box copy in deliver/11.
usage: deliver11.py GAIN"""
import json,os,sys,shutil,subprocess,time
from pathlib import Path
GAIN=sys.argv[1] if len(sys.argv)>1 else '?'
ROOT=Path('/workspace/mixes'); SRC2=ROOT/'src2'; TAG=os.environ.get('DELIVER_TAG','')   # 'ml' = the joint-picker version: deliver/11ml, dj-mix-11-ml-*
PFX='dj-mix-11-'+(TAG+'-' if TAG else '')
DEST=ROOT/'deliver'/('11'+TAG)
DEST.mkdir(parents=True,exist_ok=True)
NAME=os.environ.get('MIX_NAME','mix11_d'); META=SRC2/f'{NAME}_meta.json'; MP3=SRC2/f'{NAME}.mp3'
RCLONE=os.path.expanduser('~/bin/rclone'); REMOTE='gdrive:DJ Mixes Archive/mix11'
TITLE='DJ Grok Bot – Mix 11'+(' (ML picker)' if TAG else '')
def sh(cmd,check=True):
  print('+',' '.join(cmd),flush=True)
  r=subprocess.run(cmd,text=True,capture_output=True)
  if r.stdout: print(r.stdout,flush=True)
  if r.stderr: print(r.stderr[-2000:],flush=True)
  if check and r.returncode!=0: raise SystemExit(f'failed rc={r.returncode}: {cmd}')
  return r
titles={}
for k,v in json.load(open(ROOT/'mix10'/'titles.json')).items():
  if isinstance(v,(list,tuple)) and len(v)>=2: titles[k]=f'{v[0]} – {v[1]}'
  elif isinstance(v,str) and v: titles[k]=v
M=json.load(open(META)); BAR=M['bar_sec']
order=[(M['plan'][0]['id'],0.0)]+[(t['b'],t['start_bar']*BAR) for t in M['trans']]
fmt=lambda s:f"{int(s)//60}:{int(s)%60:02d}"
TL=DEST/(PFX+'tracklist.md')
TL.write_text('\n'.join(f"{i}. {fmt(s)} {titles.get(b,b)} (youtu.be/{b})" for i,(b,s) in enumerate(order,1))+'\n')
sh(['python3',str(ROOT/'src'/'gen_tracklist.py'),str(META),str(TL),TITLE])
k128=DEST/(PFX+'128k.mp3'); k48=DEST/(PFX+'chat48k.mp3')
sh(['ffmpeg','-loglevel','error','-y','-i',str(MP3),'-c:a','libmp3lame','-b:a','128k',str(k128)])
sh(['ffmpeg','-loglevel','error','-y','-i',str(MP3),'-c:a','libmp3lame','-b:a','48k','-ar','44100','-ac','1',str(k48)])
shutil.copy2(MP3,DEST/f'{NAME}.mp3'); shutil.copy2(META,DEST/f'{NAME}_meta.json')
(DEST/'GAIN.txt').write_text(f'gain={GAIN}\npassed {time.strftime("%Y-%m-%dT%H:%M:%S%z")}\n')
sh(['python3',str(SRC2/'blend_diag.py'),'--meta',str(META),'--out',str(DEST/'diagnostics')],check=False)
for local,name in ((k128,PFX+'128k.mp3'),(DEST/f'{NAME}.mp3',(PFX+'master.mp3' if TAG else f'{NAME}.mp3')),(TL,PFX+'tracklist.md'),(k48,PFX+'chat48k.mp3')):
  remote=f'{REMOTE}/{name}'
  sh([RCLONE,'copyto',str(local),remote])
  info=json.loads(sh([RCLONE,'lsjson',remote]).stdout)
  print(f'verify {name} local={local.stat().st_size} remote={info[0]["Size"]}')
  if int(info[0]['Size'])!=local.stat().st_size: raise SystemExit(f'Drive size mismatch {name}')
print(f'DELIVERED gain={GAIN} tracks={len(order)} length={fmt(M["len_sec"])} -> {REMOTE} and {DEST}')
print(TL.read_text())

import sys,subprocess,os,time,numpy as np
sys.path.insert(0,'/workspace/mixes/mc');import feat,soundfile as sf
R='/workspace/mixes/protrans/corpus_v2/work/mixes/'
CTX={'A':(R+'p5JM5r2J8r0.m4a',1987,2031),'B':(R+'EuPkz0GFI4g.m4a',270,312),'C':(R+'yt4VIZ4VbNE.m4a',1149,1189),'D':(R+'-IwD0v7_FuQ.m4a',4060,4100),'G':(R+'7rjxiZNYVUk.m4a',2250,2290),'F':('/workspace/mixes/mc/ctx/PZ6aQYEIqm0.m4a',4285,4375)}
os.makedirs('dm',exist_ok=True)
for k in sys.argv[1:]:
    p,a,b=CTX[k];t=time.time()
    subprocess.run(['ffmpeg','-v','error','-y','-ss',str(a-10),'-t',str(b-a+20),'-i',p,'-ac','2','-ar','44100',f'dm/{k}.wav'],check=True)
    subprocess.run(['python3','-m','demucs','-n','htdemucs','--two-stems','vocals','-j','2','-d','cpu','-o','dm/out',f'dm/{k}.wav'],check=True,capture_output=True)
    print(k,'demucs %.0fs'%(time.time()-t),flush=True)

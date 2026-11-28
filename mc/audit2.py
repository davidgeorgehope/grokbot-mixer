import json,sys,subprocess,os,numpy as np,soundfile as sf
sys.path.insert(0,'/workspace/mixes/protrans');import mc_dip_corpus as M
S=[x for x in json.load(open('/workspace/mixes/mc/audit_sample.json')) if x['vid'] in ('3Tt7qDw8uaQ','Dq1euyltNBs','LNMw2Hjm8cY')];res=[]
for i,s in enumerate(S):
    p=os.path.join(M.LOCAL,s['vid']+'.m4a')
    tmp=None
    if not os.path.exists(p):
        import tempfile,glob;tmp=tempfile.mkdtemp(prefix='aud_',dir='/workspace/mixes/mc')
        subprocess.run(['yt-dlp','-q','-f','bestaudio[ext=m4a]/bestaudio','-o',os.path.join(tmp,s['vid']+'.%(ext)s'),'https://www.youtube.com/watch?v='+s['vid']],capture_output=True)
        f=glob.glob(os.path.join(tmp,s['vid']+'.*'))
        if not f: print('download failed',s['vid']);continue
        p=f[0]
    a=max(0,s['t0']-6);b=min(s['t1']+6,s['t0']+70);w=f'/workspace/mixes/mc/dm/aud{i}.wav'
    subprocess.run(['ffmpeg','-v','error','-y','-ss',str(a),'-t',str(b-a),'-i',p,'-ac','2','-ar','44100',w],check=True)
    subprocess.run(['python3','-m','demucs','-n','htdemucs','--two-stems','vocals','-j','2','-d','cpu','-o','/workspace/mixes/mc/dm/out',w],capture_output=True)
    v,sr=sf.read(f'/workspace/mixes/mc/dm/out/htdemucs/aud{i}/vocals.wav');n,_=sf.read(f'/workspace/mixes/mc/dm/out/htdemucs/aud{i}/no_vocals.wav');v=v.mean(1);n=n.mean(1)
    r=lambda x:20*np.log10(np.sqrt((x**2).mean())+1e-9)
    rows=[(a+k,r(v[k*sr:(k+1)*sr])-r(n[k*sr:(k+1)*sr]),r(v[k*sr:(k+1)*sr])) for k in range(len(v)//sr)]
    inside=[x for x in rows if s['t0']<=x[0]<s['t1']];outside=[x for x in rows if not(s['t0']<=x[0]<s['t1'])]
    out=dict(**s,secs_voice_above_bed=int(sum(1 for x in inside if x[1]>0 and x[2]>-35)),inside_s=len(inside),med_ratio_in=round(float(np.median([x[1] for x in inside])),1),med_ratio_out=round(float(np.median([x[1] for x in outside])) if outside else 0,1))
    print(out,flush=True);res.append(out)
    if tmp:
        import shutil;shutil.rmtree(tmp,True)
json.dump(res,open('/workspace/mixes/mc/audit_result2.json','w'),indent=1)

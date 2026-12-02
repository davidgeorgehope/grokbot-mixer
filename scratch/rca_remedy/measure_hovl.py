import subprocess,re,json,random,os,numpy as np,soundfile as sf,shutil
from scipy.signal import butter,sosfilt
BAR=240/174
def cut(src,ss,dst,gain=0.0):
    subprocess.check_call(['ffmpeg','-v','error','-y','-ss',f'{ss:.3f}','-t',f'{24*BAR:.3f}','-i',src,'-af',f'volume={gain}dB','-ar','44100','-c:a','libmp3lame','-b:a','320k',dst])
def lufs(p):
    r=subprocess.run(['ffmpeg','-nostats','-i',p,'-af','ebur128','-f','null','-'],capture_output=True,text=True); return float(re.findall(r'I:\s+(-?\d+\.\d) LUFS',r.stderr)[-1])
old_src='/workspace/mixes/src2/mix12.mp3'; new_src='/workspace/mixes/src2/rca_remedy_hovl_clip.mp3'
cut(old_src,1596*BAR,'/tmp/o.mp3'); cut(new_src,12*BAR,'/tmp/n.mp3')
lo,ln=lufs('/tmp/o.mp3'),lufs('/tmp/n.mp3'); tgt=min(lo,ln)
cut(old_src,1596*BAR,'/tmp/om.mp3',tgt-lo); cut(new_src,12*BAR,'/tmp/nm.mp3',tgt-ln)
def pcm(p):
    r=subprocess.run(['ffmpeg','-v','error','-i',p,'-f','f32le','-ac','1','-ar','44100','-'],capture_output=True,check=True); return np.frombuffer(r.stdout,np.float32)
xo,xn=pcm('/tmp/om.mp3'),pcm('/tmp/nm.mp3'); n=min(len(xo),len(xn)); xo,xn=xo[:n],xn[:n]
def bars(x,lo_,hi_):
    z=sosfilt(butter(4,[lo_,min(hi_,22000)],'bandpass',fs=44100,output='sos'),x); return np.array([20*np.log10(np.sqrt(np.mean(z[int(i*BAR*44100):int((i+1)*BAR*44100)]**2))+1e-9) for i in range(24)])
rep={'lufs_old':lo,'lufs_new':ln,'matched':tgt,'corr':float(np.corrcoef(xo,xn)[0,1])}
for nm,(a,b) in {'bass':(25,150),'snare_body':(150,400),'mids':(150,2000),'crack':(1000,5000),'highs':(2000,16000),'hats':(6000,16000)}.items():
    d=bars(xn,a,b)-bars(xo,a,b); rep[nm+'_new_minus_old_per_bar']=[round(float(v),1) for v in d]; rep[nm+'_mean_abs_diff_db_blend_bars(4-16)']=round(float(np.mean(np.abs(d[4:16]))),2)
print(json.dumps({k:v for k,v in rep.items() if 'per_bar' not in k},indent=1)); print('highs per-bar new-old (bars 1596..1619):',rep['highs_new_minus_old_per_bar']); print('hats:',rep['hats_new_minus_old_per_bar']); print('mids:',rep['mids_new_minus_old_per_bar']); print('bass:',rep['bass_new_minus_old_per_bar'])
aud=(rep['corr']<0.9) and (rep['highs_mean_abs_diff_db_blend_bars(4-16)']>=1.0)
rep['audibly_different']=bool(aud); print('audibly different (corr<0.9 and highs mean|diff|>=1 dB):',aud)
json.dump(rep,open('ab_measure_hovl.json','w'),indent=1)

import sys,numpy as np,torch,subprocess
torch.set_num_threads(2)
from silero_vad import load_silero_vad,get_speech_timestamps
m=load_silero_vad()
R='/workspace/mixes/protrans/corpus_v2/work/mixes/'
CTX={'A':(R+'p5JM5r2J8r0.m4a',1987,2031),'B':(R+'EuPkz0GFI4g.m4a',270,312),'C':(R+'yt4VIZ4VbNE.m4a',1149,1189),'D':(R+'-IwD0v7_FuQ.m4a',4060,4100),'G':(R+'7rjxiZNYVUk.m4a',2250,2290),'F':('/workspace/mixes/mc/ctx/PZ6aQYEIqm0.m4a',4285,4375)}
def probs(path,t0,t1):
    o=subprocess.run(['ffmpeg','-v','error','-ss',str(t0),'-t',str(t1-t0),'-i',path,'-ac','1','-ar','16000','-f','f32le','-'],capture_output=True).stdout
    y=torch.from_numpy(np.frombuffer(o,np.float32).copy())
    p=[]
    m.reset_states()
    for i in range(0,len(y)-511,512): p.append(float(m(y[i:i+512],16000)))
    return np.array(p)  # 31.25 /s
for k,(pth,a,b) in CTX.items():
    t0=a-60;p=probs(pth,t0,b+60);sec=p[:len(p)//31*31].reshape(-1,31).mean(1)
    i0,i1=60,60+(b-a)
    print(k,'inside mean %.2f frac>0.5 %.2f | outside mean %.2f frac>.5 %.2f'%(sec[i0:i1].mean(),(sec[i0:i1]>0.5).mean(),np.r_[sec[:i0-5],sec[i1+5:]].mean(),(np.r_[sec[:i0-5],sec[i1+5:]]>0.5).mean()))
    if k=='F': print(np.round(sec[40:120],1))

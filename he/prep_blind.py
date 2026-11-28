#!/usr/bin/env python3
"""Blind-eval prep (DJ-17). Decode each source to an anonymous 44.1k stereo 16-bit wav (no metadata) and write
he/blind/boundaries.json (id -> listed next-track start times, seconds; same kind of number for pro and ours).
The key (id -> real source) goes to /workspace/private/harness_eval_key.json and is never read by the harness."""
import json, os, re, subprocess, secrets, glob, sys
R='/workspace/mixes'; OUT=f'{R}/he/blind'; os.makedirs(OUT,exist_ok=True)
KEY='/workspace/private/harness_eval_key.json'
def pro_times(yt):
    ts=set()
    for f in ('accepted.jsonl','rejected.jsonl','legacy_33.jsonl'):
        p=f'{R}/protrans/corpus_v2/{f}'
        if os.path.exists(p):
            for l in open(p):
                try: r=json.loads(l)
                except: continue
                if (r.get('mix_url') or '').endswith(yt) or r.get('video_id')==yt:
                    if r.get('t_b') is not None: ts.add(float(r['t_b']))
    for r in json.load(open(f'{R}/protrans/results/admitted.json')):
        if r['mix_url'].endswith(yt): ts.add(float(r['t_b']))
    g=json.load(open(f'{R}/protrans/results/growth_queue.json'))
    for s in g['sets']:
        if s['yt']==yt:
            for c in s['candidates']: ts.add(float(c['t_b']))
    return sorted(ts)
def md_times(path):
    out=[]
    for l in open(path):
        m=re.match(r'\s*\d+\.\s+(\d+):(\d+)(?::(\d+))?\s',l)
        if m:
            a=[int(x) for x in m.groups() if x is not None]
            out.append(a[0]*3600+a[1]*60+a[2] if len(a)==3 else a[0]*60+a[1])
    return out[1:]  # starts of tracks 2..n
SRC=[
 ('pro','Maduk Liquicity Lunar 2025',f'{R}/scratch/he_dl/PZ6aQYEIqm0.m4a',pro_times('PZ6aQYEIqm0'),0),
 ('pro','Netsky Hospital Classics (livestream, from 1444 s)',f'{R}/scratch/he_dl/0yIOFIW4Eow.m4a',pro_times('0yIOFIW4Eow'),1444),
]
for yt,name in [('nodB5gqt_mU','MrMoM'),('p5JM5r2J8r0','Sound Territory'),('yt4VIZ4VbNE','KushSessions'),('7rjxiZNYVUk','Shogun Audio'),('EuPkz0GFI4g','Liquicity'),('-IwD0v7_FuQ','Hikari Sakai')]:
    SRC.append(('pro',name,f'{R}/protrans/corpus_v2/work/mixes/{yt}.m4a',pro_times(yt),0))
SRC+=[
 ('ours','Mix 08 (delivered 128k)',f'{R}/deliver/08/dj-mix-08-128k.mp3',md_times(f'{R}/deliver/08/dj-mix-08-tracklist.md'),0),
 ('ours','Mix 10 r6i',f'{R}/deliver/mix10_r6i/mix10_r6i.mp3',md_times(f'{R}/deliver/mix10_r6i/dj-mix-10-r6i-tracklist.md'),0),
 ('ours','Mix 11 plan A',f'{R}/src2/mix11_a_master.wav',[t['start_bar']*1.3793103448275863 for t in json.load(open(f'{R}/src2/mix11_a_meta.json'))['trans']],0),
]
key={}; bnd={}
order=list(range(len(SRC))); import random; random.SystemRandom().shuffle(order)
for i in order:
    kind,name,path,ts,skip=SRC[i]
    if not os.path.exists(path): print('MISSING',name,path); continue
    sid='set_'+secrets.token_hex(2)
    wav=f'{OUT}/{sid}.wav'
    cmd=['ffmpeg','-v','error','-y']+(['-ss',str(skip)] if skip else [])+['-i',path,'-map_metadata','-1','-ac','2','-ar','44100','-c:a','pcm_s16le',wav]
    subprocess.run(cmd,check=True)
    dur=float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',wav]))
    tt=[round(t-skip,2) for t in ts if t-skip>60 and t-skip<dur-30]
    key[sid]=dict(kind=kind,name=name,src=path,skip=skip,n_bounds=len(tt),dur=round(dur,1))
    bnd[sid]=dict(dur=round(dur,1),entries=tt)
    print(sid,round(dur/60,1),'min',len(tt),'boundaries',flush=True)
json.dump(bnd,open(f'{OUT}/boundaries.json','w'),indent=1)
json.dump(key,open(KEY,'w'),indent=1); os.chmod(KEY,0o600)

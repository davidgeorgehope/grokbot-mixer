#!/usr/bin/env python3
"""Issue #69: are our files the full release, or short radio/video edits?
  audit   <crate.txt> <titles.json> <out.json>              our length (st json, back at the original tempo) vs the release length
                                                            (MusicBrainz recordings, Deezer as the second source); SHORT = >15% under.
  refetch <audit.json> <titles.json> <out.json> [max_n]     for each SHORT track: search YouTube on the Mac (residential, cookies) for an
                                                            Original/Extended Mix upload whose duration matches the release, download it,
                                                            prep it on the box (add_track.sh) and record old->new. Never deletes the old track.
Rules are rule-based (see pick_upload). Nothing found -> the track stays, flagged SHORT in the audit (loud, never silent)."""
import json,os,re,sys,time,statistics,subprocess,urllib.request,urllib.parse
R='/workspace/mixes';SRC2=f'{R}/src2';SHORT=0.85
UA='grokbot-mixer/1.0 (davidgeorgehope; weekly fulllen audit)'
BADV=re.compile(r'\b(radio|edit|live|instrumental|acapella|a cappella|clean|vip|mixed|mix cut|sped|slowed|nightcore|reverb|1 hour|loop|karaoke|cover|teaser|preview|premieres?|performs?|set|session|stream|episode|mixed by|boiler room|festival|showcase)\b',re.I)

def get(url,tries=3):
  for k in range(tries):
    try:
      req=urllib.request.Request(url,headers={'User-Agent':UA,'Accept':'application/json'})
      return json.load(urllib.request.urlopen(req,timeout=20))
    except Exception as e:
      if k==tries-1:raise
      time.sleep(2+3*k)

def split_title(s):
  s=s.replace('—','–');parts=re.split(r'\s+[–-]\s+',s,maxsplit=1)
  if len(parts)<2:return None,s
  artist,title=parts
  feat=re.search(r'\((?:ft\.?|feat\.?)[^)]*\)',title,re.I)
  title=re.sub(r'\((?:ft\.?|feat\.?)[^)]*\)','',title,flags=re.I).strip()
  artist=re.split(r'\s+(?:ft\.?|feat\.?|&|x|,)\s+',artist,flags=re.I)[0].strip()
  return artist,title
def norm(t):
  t=re.sub(r'\((original mix|original|album version)\)','',t,flags=re.I)
  return re.sub(r'[^a-z0-9]+',' ',t.lower()).strip()
def core(t):return norm(re.sub(r'\([^)]*\)|\[[^\]]*\]','',t))
def remix_tag(t):
  m=re.search(r'\(([^)]*(remix|rework|refix|vip|bootleg)[^)]*)\)',t,re.I);return norm(m.group(1)) if m else ''

def ours_len(tid):
  j=json.load(open(f'{SRC2}/st/{tid}.json'));return j['dur']*174.0/float(j['orig_bpm'])   # st/<id>.wav is stretched to 174

def mb_lengths(artist,title):
  q=f'artist:"{artist}" AND recording:"{core(title)}"';d=get('https://musicbrainz.org/ws/2/recording?fmt=json&limit=40&query='+urllib.parse.quote(q))
  time.sleep(1.1);rt=remix_tag(title);out=[]
  for r in d.get('recordings',[]):
    if r.get('score',0)<85 or not r.get('length'):continue
    t=r.get('title','');dis=r.get('disambiguation','')
    if core(t)!=core(title) or remix_tag(t)!=rt:continue
    if BADV.search(t+' '+dis) or re.search(r'extended',t+' '+dis,re.I):continue
    out.append(r['length']/1000)
  return out
def deezer_lengths(artist,title):
  q=f'artist:"{artist}" track:"{core(title)}"';d=get('https://api.deezer.com/search?limit=25&q='+urllib.parse.quote(q));rt=remix_tag(title);out=[]
  for r in d.get('data',[]):
    t=r.get('title','')
    if core(t)!=core(title) or remix_tag(t)!=rt or BADV.search(t) or re.search(r'extended',t,re.I):continue
    out.append(float(r['duration']))
  return out

def audit(crate,titles,out):
  T=json.load(open(titles));ids=open(crate).read().split();rows=[]
  for tid in ids:
    row=dict(id=tid,title=T.get(tid));
    try:row['ours_s']=round(ours_len(tid),1)
    except Exception as e:row.update(status='NO_ANALYSIS',err=str(e));rows.append(row);continue
    a,t=split_title(T.get(tid,''))
    if not a:row.update(status='NO_TITLE');rows.append(row);print(tid,'NO_TITLE',flush=True);continue
    src=None;L=[]
    try:L=mb_lengths(a,t);src='musicbrainz'
    except Exception as e:row['mb_err']=str(e)[:120]
    if not L:
      try:L=deezer_lengths(a,t);src='deezer'
      except Exception as e:row['dz_err']=str(e)[:120]
    if not L:row.update(status='NO_REFERENCE');rows.append(row);print(tid,'NO_REFERENCE',T.get(tid),flush=True);continue
    ref=statistics.median(L);ratio=row['ours_s']/ref
    row.update(ref_s=round(ref,1),ref_src=src,ref_n=len(L),ratio=round(ratio,3),status='SHORT' if ratio<SHORT else 'OK')
    print(tid,row['status'],f"ours {row['ours_s']:.0f}s ref {ref:.0f}s ({src} n={len(L)}) ratio {ratio:.2f}",T.get(tid),flush=True);rows.append(row)
  S=dict(at=time.strftime('%Y-%m-%dT%H:%M:%S%z'),crate=crate,threshold=SHORT,rows=rows,
         short=[r['id'] for r in rows if r.get('status')=='SHORT'],no_reference=[r['id'] for r in rows if r.get('status') in('NO_REFERENCE','NO_TITLE')])
  json.dump(S,open(out,'w'),indent=1);print('SHORT',len(S['short']),'of',len(rows),'no_reference',len(S['no_reference']));return S

def pick_upload(cands,title,ref,ours):
  """rule-based: duration within [0.92, 1.40] x release (an extended mix is welcome), longer than ours by >=10%, title holds the track's core
  title and no bad-version word (and the same remix tag); rank: 'original mix'/'extended' in title, '- Topic' channel, then closest to release"""
  rt=remix_tag(title);ok=[]
  for c in cands:
    d=c.get('duration') or 0;t=c.get('title') or ''
    if not(0.92*ref<=d<=1.40*ref and d>=1.10*ours):continue
    if core(title) not in norm(t) or BADV.search(t) or (rt and rt not in norm(t)) or (not rt and remix_tag(t)):continue
    ok.append(c)
  ok.sort(key=lambda c:(not re.search(r'original mix|extended',c.get('title',''),re.I),not str(c.get('channel') or c.get('uploader') or '').endswith('- Topic'),abs((c.get('duration') or 0)-ref)))
  return ok[0] if ok else None

def mac(cmd,timeout=600):
  host=subprocess.run(['bash','-c','. /workspace/mixes/config.env; echo $TRAIN_HOST'],capture_output=True,text=True).stdout.strip()
  return subprocess.run(['ssh','-o','BatchMode=yes','-o','ConnectTimeout=20',host,cmd],capture_output=True,text=True,timeout=timeout),host

def refetch(auditf,titles,out,max_n=99):
  A=json.load(open(auditf));T=json.load(open(titles));done=json.load(open(out)) if os.path.exists(out) else dict(swaps={},failed={})
  YT='export PATH=$HOME/.ytdlp-nightly/bin:/opt/homebrew/bin:$PATH; yt-dlp </dev/null --cookies-from-browser chrome'
  n=0
  for r in A['rows']:
    if r.get('status')!='SHORT' or r['id'] in done['swaps'] or n>=max_n:continue
    n+=1;tid=r['id'];a,t=split_title(T[tid]);q=f'ytsearch12:{a} {core(t)} original mix'
    p,host=mac(f"{YT} --flat-playlist -J {json.dumps(q)}")
    try:cands=json.loads(p.stdout).get('entries',[])
    except Exception:done['failed'][tid]=f'search failed: {p.stderr[-200:]}';continue
    c=pick_upload(cands,t,r['ref_s'],r['ours_s'])
    if not c:done['failed'][tid]=f"no upload in [0.92,1.40]x release {r['ref_s']:.0f}s among {len(cands)} results";print(tid,'NO MATCH',flush=True);continue
    new=c['id'];print(tid,'->',new,c.get('title'),c.get('duration'),c.get('channel'),flush=True)
    if not os.path.exists(f'{SRC2}/{new}.m4a'):
      p,_=mac(f"mkdir -p ~/tmp/wkfetch && cd ~/tmp/wkfetch && {YT} -f 'ba[ext=m4a]' -o '{new}.m4a' https://www.youtube.com/watch?v={new}",timeout=900)
      cp=subprocess.run(['scp','-q','-o','BatchMode=yes',f'{host}:tmp/wkfetch/{new}.m4a',f'{SRC2}/{new}.m4a'])
      mac(f'rm -f ~/tmp/wkfetch/{new}.m4a')   # Mac scratch cleaned at once (the listener 11-29)
      if cp.returncode or not os.path.exists(f'{SRC2}/{new}.m4a'):done['failed'][tid]=f'download failed: {p.stderr[-200:]}';continue
    if not os.path.exists(f'{SRC2}/st/{new}.json'):
      pr=subprocess.run(['bash','add_track.sh',new],cwd=SRC2,capture_output=True,text=True)
      if pr.returncode or not os.path.exists(f'{SRC2}/st/{new}.json'):done['failed'][tid]=f'add_track failed: {(pr.stderr or pr.stdout)[-300:]}';continue
    done['swaps'][tid]=dict(new=new,title=T[tid],upload_title=c.get('title'),upload_s=c.get('duration'),ref_s=r['ref_s'],ours_s=r['ours_s'],channel=c.get('channel'))
    json.dump(done,open(out,'w'),indent=1)
  json.dump(done,open(out,'w'),indent=1);print('swaps',len(done['swaps']),'failed',len(done['failed']));return done

if __name__=='__main__':
  a=sys.argv
  if a[1]=='audit':audit(a[2],a[3],a[4])
  elif a[1]=='refetch':refetch(a[2],a[3],a[4],int(a[5]) if len(a)>5 else 99)
  else:sys.exit(__doc__)

#!/usr/bin/env python3
"""Sub-bar vocal-line features at drops/exits, pros vs Mix 12 (maps/ from phrase_map.py). Output measure.json.
Vocal line: slots (1/8 bar) with vocal-stem energy within REL dB of the crop p95 (floor -45 dB); gaps <= GAP slots bridged, lines < MINLEN slots dropped.
Features per incoming drop:
  in_depth  : bars the incoming line has been running at the drop (0 if no incoming line spans the drop)
  out_line  : outgoing deck audible (fader gain > 0.3) and an outgoing line spans the drop (>= SPAN bars each side)
  out_depth / out_left : how far into / before the end of that outgoing line
  any_line  : either audible deck has a line spanning the drop by >= SPAN bars each side
Per exit: exit_line (outgoing line spans the exit), exit_depth, exit_left."""
import json,glob,os,sys,numpy as np
H=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,'/workspace/mixes/protrans/replica');import eval_gate as EG
REL=12;FLOOR=-45;GAP=2;MINLEN=2;VG=0.3;SPAN=float(os.environ.get('SPAN',0.5))
def lines(env,ref=None):
    e=np.asarray(env);ref=np.percentile(e,95) if ref is None else ref;a=e>max(ref-REL,FLOOR)
    L=[];i=0;n=len(a)
    while i<n:
        if not a[i]:i+=1;continue
        j=i
        while True:
            k=j+1
            while k<n and not a[k] and k-j-1<GAP+1:k+=1
            if k<n and a[k] and k-j-1<=GAP:j=k
            else:break
        if j-i+1>=MINLEN:L.append((i,j+1))
        i=j+1
    return L
class Map:
    def __init__(s,p):
        d=json.load(open(p));s.k0=d['k0'];s.res=d['res'];s.env=d['env_db'];s.L=lines(s.env)
    def at(s,src_bar):
        """line spanning source position (bars): (depth_bars,left_bars) or None"""
        x=(src_bar-s.k0)*s.res
        if not (0<=x<len(s.env)):return 'oob'
        for a,b in s.L:
            if a<=x<b:return ((x-a)/s.res,(b-x)/s.res)
        return None
def drop_feats(MA,MB,ka,kb,a_aud):
    ib=MB.at(kb);ia=MA.at(ka)
    if ib=='oob' or ia=='oob':return None
    in_depth=ib[0] if ib else 0.0
    out_line=bool(a_aud and ia and ia[0]>=SPAN and ia[1]>=SPAN)
    in_span=bool(ib and ib[0]>=SPAN and ib[1]>=SPAN)
    return dict(in_depth=round(in_depth,3),in_left=round(ib[1],3) if ib else 0.0,in_span=in_span,out_line=out_line,
                out_depth=round(ia[0],3) if ia else 0.0,out_left=round(ia[1],3) if ia else 0.0,any_line=out_line or in_span)
def exit_feats(MA,ka):
    ia=MA.at(ka)
    if ia=='oob':return None
    return dict(exit_line=bool(ia and ia[0]>=SPAN and ia[1]>=SPAN),exit_depth=round(ia[0],3) if ia else 0.0,exit_left=round(ia[1],3) if ia else 0.0)
def pros():
    acc={};[acc.setdefault(json.loads(l)['id'],json.loads(l)) for l in open('/workspace/mixes/protrans/corpus_v2/accepted.jsonl')]
    D=[];X=[]
    for pa in sorted(glob.glob(f'{H}/maps/*_a.json')):
        fid=os.path.basename(pa)[:-7]
        if fid.startswith('mix12') or not os.path.exists(f'{H}/maps/{fid}_b.json'):continue
        f=json.load(open(f'/workspace/mixes/protrans/corpus_v2/features/{fid}.json'));dl=f['deck_levels'];s,_,_=EG.entry_from_curves(dl['all']['a'],dl['all']['b']);cue=f['cue'];n=dl['n_bars']
        MA=Map(pa);MB=Map(f'{H}/maps/{fid}_b.json')
        ga=np.maximum(dl['mids']['a'],dl['highs']['a']);aud=lambda i:0<=i<n and 10**(ga[int(i)]/20)>VG
        sec=f"/workspace/mixes/src2/st/{f['track_b']['yt']}.sections.json"
        if os.path.exists(sec):
            for kd,_e in json.load(open(sec)).get('drops',[]):
                i=kd-cue['incoming_bar']+s
                if s-4<=i<n:
                    r=drop_feats(MA,MB,cue['outgoing_bar']+i-s,kd,aud(i))
                    if r:r.update(id=fid,i=round(i-s,2));D.append(r)
        e=next((i for i in range(int(s)+1,n) if aud(i-1) and not aud(i)),None)
        if e is not None:
            r=exit_feats(MA,cue['outgoing_bar']+e-s)
            if r:r.update(id=fid);X.append(r)
    return D,X
def mix12():
    sys.path.insert(0,'/workspace/mixes/src/tests');os.environ['MIX_NAME']='mix12';import checks as C
    m=C.meta();Dk={d['id']:d for d in m['decks']};ev=json.load(open(f'{H}/mix12_vocal_events.json'));D=[];X=[]
    eff=lambda d,bar:C.gain_at(d,'gain',bar+.5)*max(C.gain_at(d,'mid',bar+.5),C.gain_at(d,'high',bar+.5))
    for bl in ev:
        fid=f"mix12_{bl['i']:02d}";MA=Map(f'{H}/maps/{fid}_a.json');MB=Map(f'{H}/maps/{fid}_b.json');a,b=Dk[bl['a']],Dk[bl['b']]
        src=lambda d,bar:d['full_map'][min(max(bar-d['start_bar'],0),len(d['full_map'])-1)][0]
        for e in bl['events']:
            t=e['bar']*C.BAR;ts=f"{int(t//60)}:{int(t%60):02d}"
            if e['kind']=='in_drop':
                r=drop_feats(MA,MB,src(a,e['bar']),src(b,e['bar']),eff(a,e['bar'])>=VG)
                if r:r.update(blend=bl['i'],t=ts);D.append(r)
            if e['kind']=='out_exit':
                r=exit_feats(MA,src(a,e['bar']-1)+1)
                if r:r.update(blend=bl['i'],t=ts);X.append(r)
    return D,X
def ci(x,B=2000,seed=0):
    x=np.asarray(x,float);rng=np.random.default_rng(seed);bs=[rng.choice(x,len(x)).mean() for _ in range(B)]
    return [round(float(x.mean()),3),round(float(np.percentile(bs,2.5)),3),round(float(np.percentile(bs,97.5)),3)]
if __name__=='__main__':
    PD,PX=pros();MD,MX=mix12()
    S=dict(span=SPAN,pro_drops=len(PD),pro_exits=len(PX),
      pro_out_line_at_drop=ci([d['out_line'] for d in PD]),pro_in_span_at_drop=ci([d['in_span'] for d in PD]),pro_any_line_at_drop=ci([d['any_line'] for d in PD]),
      pro_exit_line=ci([x['exit_line'] for x in PX]),
      pro_in_depth_pcts=np.percentile([d['in_depth'] for d in PD],[50,75,90,95]).round(2).tolist(),
      pro_out_depth_pcts_when_line=np.percentile([d['out_depth'] for d in PD if d['out_line']] or [0],[50,90]).round(2).tolist(),
      mix12_out_line_at_drop=ci([d['out_line'] for d in MD]),mix12_any_line_at_drop=ci([d['any_line'] for d in MD]),mix12_exit_line=ci([x['exit_line'] for x in MX]))
    json.dump(dict(summary=S,pro_drops=PD,pro_exits=PX,mix12_drops=MD,mix12_exits=MX),open(f'{H}/measure.json','w'),indent=1)
    print(json.dumps(S,indent=1))
    for d in MD:print('M12 drop',d)
    for x in MX:print('M12 exit',x)

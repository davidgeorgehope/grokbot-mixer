#!/usr/bin/env python3
"""Mid-vocal-phrase audit. Bar-level demucs vocal energy (st/<id>.json bar.voc), same 'has vocal' rule as src/tests/checks.py vocal_bars (within 12 dB of p95).
Mix 12: events per blend. Pros: same events on corpus_v2 blends with cached per-bar stems (/workspace/scratch/v1pro)."""
import os,sys,json,glob,numpy as np
os.environ['MIX_NAME']='mix12'
sys.path.insert(0,'/workspace/mixes/src/tests'); import checks as C
ST='/workspace/mixes/src2/st';BAR=C.BAR;REL=12;VG=0.3;FLOOR=-45.0
def active_series(v,ref=None,ks=None):
    v=np.asarray(v,float);ref=np.percentile(v,95) if ref is None else ref
    return v>max(ref-REL,FLOOR)
def phrase_info(act,k):
    """phrase containing bar k (gap <=1 bar bridged): (onset_idx,end_idx) or None"""
    if not (0<=k<len(act)) or not act[k]: return None
    a=k
    while a>0 and (act[a-1] or (a>1 and act[a-2])): a-=1
    b=k
    while b<len(act)-1 and (act[b+1] or (b<len(act)-2 and act[b+2])): b+=1
    while not act[a]: a+=1
    while not act[b]: b-=1
    return a,b
def mid(act,k):
    """event on boundary before bar k: vocal sung in bar k-1 AND bar k"""
    return 1<=k<len(act) and bool(act[k-1] and act[k])
def mix12():
    m=C.meta();rows=[];D={d['id']:d for d in m['decks']}
    for ti,t in enumerate(m['trans']):
        a,b=D[t['a']],D[t['b']]
        va,_=C.src_voc(a['id']);vb,_=C.src_voc(b['id'])
        ra=C.src_voc(a['id'])[1];rb=C.src_voc(b['id'])[1]
        acta=active_series(va);actb=active_series(vb)
        sec=json.load(open(f"{ST}/{b['id']}.sections.json"))
        def eff(d,bar): return C.gain_at(d,'gain',bar+.5)*max(C.gain_at(d,'mid',bar+.5),C.gain_at(d,'high',bar+.5))
        # outgoing exit: first bar >= start where a's audibility < VG
        ex=None
        for bar in range(t['start_bar'],a['end_bar']+1):
            if eff(a,bar)<VG: ex=bar;break
        if ex is None: ex=a['end_bar']
        ka=lambda bar: a['full_map'][min(max(bar-a['start_bar'],0),len(a['full_map'])-1)][0]
        kb=lambda bar: b['full_map'][min(max(bar-b['start_bar'],0),len(b['full_map'])-1)][0]
        ev=[]
        # incoming drops heard in/near the blend (b audible, within start-4..end+8)
        drops=[d[0] for d in sec.get('drops',[])]
        for i,(k,stem) in enumerate(b['full_map']):
            bar=b['start_bar']+i
            if k in drops and t['start_bar']-4<=bar<=t['end_bar']+8:
                kk=k;pa=phrase_info(actb,kk)
                a_aud=eff(a,bar)>=VG;ka_=ka(bar)
                ev.append(dict(kind='in_drop',bar=bar,t=bar*BAR,b_mid_phrase=mid(actb,kk),b_phrase=pa and [kk-pa[0],pa[1]-pa[0]+1],
                    out_vocal_audible=bool(a_aud and 0<=ka_<len(acta) and acta[ka_]),out_gain=round(eff(a,bar),2)))
        k=ka(ex);pa=phrase_info(acta,k-1)
        ev.append(dict(kind='out_exit',bar=ex,t=ex*BAR,a_mid_phrase=mid(acta,k),a_phrase=pa and [k-1-pa[0],pa[1]-pa[0]+1]))
        sb=t['swap_bar'];k=ka(sb);pa=phrase_info(acta,k)
        ev.append(dict(kind='swap',bar=sb,t=sb*BAR,a_vocal=bool(0<=k<len(acta) and acta[k]),a_phrase=pa and [k-pa[0],pa[1]-pa[0]+1],
                       b_vocal=bool(0<=kb(sb)<len(actb) and actb[kb(sb)]), a_mid_phrase=mid(acta,k)))
        rows.append(dict(i=ti+1,a=a['id'],b=b['id'],start=t['start_bar']*BAR,events=ev))
    return rows
if __name__=='__main__':
    r=mix12();json.dump(r,open('mix12_vocal_events.json','w'),indent=1)
    def f(s):return f"{int(s//60)}:{int(s%60):02d}"
    for x in r:
        print(f"blend {x['i']} start {f(x['start'])} {x['a']}>{x['b']}")
        for e in x['events']:print('   ',e['kind'],f(e['t']),{k:v for k,v in e.items() if k not in('kind','bar','t')})
def deepmid(act,k):
    p=phrase_info(act,k)
    return bool(p and mid(act,k) and k-p[0]>=4 and p[1]-k>=2)

import json,numpy as np,os
from lane_stats import lane,db
ST='/workspace/mixes/src2/st/'
def indrop(id,b):
    p=ST+id+'.sections.json'
    if not os.path.exists(p): return None
    s=json.load(open(p)); return any(a<=b<e for a,e in s['drops'])
def run(path):
    m=json.load(open(path)); decks=m['decks']; out=[]
    for i,t in enumerate(m['trans']):
        A=B=None
        for d in decks:
            if d['id']==t['a'] and d['start_bar']<=t['start_bar']<d['end_bar']+1: A=d
            if d['id']==t['b'] and abs(d['start_bar']-t['start_bar'])<2: B=d
        s,e=int(t['start_bar']),int(t['end_bar']); n=0; nh=0; nk=0; tot=0
        for mb in range(s,e):
            bars=np.array([mb+0.5]); ga=db(lane(A,'gain',bars))[0]; gb=db(lane(B,'gain',bars))[0]
            ha=ga+db(lane(A,'high',bars))[0]; hb=gb+db(lane(B,'high',bars))[0]
            ma=ga+db(lane(A,'mid',bars))[0]; mbb=gb+db(lane(B,'mid',bars))[0]
            ja=mb-A['start_bar']; jb=mb-B['start_bar']
            if not(0<=ja<len(A['full_map']) and 0<=jb<len(B['full_map'])): continue
            da=indrop(A['id'],A['full_map'][ja][0]); dbb=indrop(B['id'],B['full_map'][jb][0])
            if da and dbb:
                tot+=1
                if ha>-6 and hb>-6: nh+=1
                if ha>-6 and hb>-6 and ma>-6 and mbb>-6: nk+=1
        out.append(dict(i=i,a=t['a'],b=t['b'],L=e-s,both_drop_bars=tot,both_drop_highs_full=nh,both_drop_kit_full=nk))
    return out
if __name__=='__main__':
    R={}
    for nm,p in (('mix12','/workspace/mixes/src2/mix12_meta.json'),('mix11v4','/workspace/mixes/src2/mix11_d_meta.json')):
        R[nm]=run(p); json.dump(R[nm],open(f'dd_{nm}.json','w'))
        x=[r for r in R[nm] if r['L']==16]
        print(nm,'L16 n',len(x),'both-in-drop bars',sorted(r['both_drop_bars'] for r in x),'\n  both-drop & highs both full',sorted(r['both_drop_highs_full'] for r in x),'\n  both-drop & mids+highs both full',sorted(r['both_drop_kit_full'] for r in x))
    print([ (r['a'][:5],r['b'][:5],r['both_drop_bars'],r['both_drop_highs_full'],r['both_drop_kit_full']) for r in R['mix12'] if r['a']=='04459SswOpM'])

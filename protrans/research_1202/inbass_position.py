"""Where does the incoming source bass first reach body, as a fraction of the blend window?
Pros (185 st-backed corpus_v2 blends, same live detector + locate anchor as research_1130) vs our engines' picks
(research_1201 measure_* on dev27 / fresh18, live default windows). Read-only."""
import json, os, sys, numpy as np
ROOT='/workspace/mixes'; sys.path.insert(0,f'{ROOT}/src2'); sys.path.insert(0,f'{ROOT}/protrans/research_1130')
import band_eq as B
import measure_never_pro as M
def pro_rows():
  d=json.load(open(f'{ROOT}/protrans/replica/band_eq/band_eq_pro.json')); out=[]
  for r in (x for x in d['rows'] if x.get('ok')):
    f=f'{ROOT}/protrans/corpus_v2/features/{r["id"]}.json'
    if not os.path.exists(f): continue
    ft=json.load(open(f)); yb=ft['track_b']['yt']; lb=(ft.get('cue') or {}).get('locate_b') or {}
    p=next((f'{s}/{yb}.json' for s in (f'{ROOT}/src2/st',f'{ROOT}/src2_pin_n1121/st') if os.path.exists(f'{s}/{yb}.json')),None)
    if not p or not lb.get('track_t') or lb.get('mix_t') is None: continue
    st=json.load(open(p)); lo=st['bar'].get('low')
    if lo is None: continue
    downs=np.array(st['downs']); b0=float(np.interp(lb['track_t']*st['orig_bpm']/174.0,downs,np.arange(len(downs))))
    off=b0-lb['mix_t']*174/240.0
    try: bar,kind=B.source_bass_entry(lo,r['blend_start']+off,r['blend_end']+off)
    except B.BandEqError: continue
    X=float(r['blend_bars']); s0=int(np.floor(max(0,r['blend_start']+off)))
    at=None if bar is None else bar-s0
    out.append(dict(id=r['id'],dj=r.get('dj'),kind=kind,X=X,at=at,frac=None if at is None else at/X))
  return out
def ours(path):
  d=json.load(open(path)); out=[]
  for v in d['rows']:
    k=v.get('id'); ib=v.get('in_bass') or {}; X=v.get('X')
    if not ib or not X: continue
    at=ib.get('at'); out.append(dict(id=k,kind=ib['kind'],X=X,at=at,frac=None if at is None else at/X))
  return out
def summ(rs,name):
  n=len(rs); k={c:sum(r['kind']==c for r in rs) for c in ('already','first','never')}
  fr=np.array([r['frac'] for r in rs if r['kind']=='first'])
  late=[r for r in rs if r['kind']=='first' and r['at']>=r['X']-2]
  late_frac=[r for r in rs if r['kind']=='first' and r['frac']>=0.85]
  return dict(set=name,n=n,kinds=k,first_frac_median=float(np.median(fr)) if len(fr) else None,
              first_frac_p75=float(np.percentile(fr,75)) if len(fr) else None,
              late_last2_n=len(late),late_last2_rate=len(late)/n if n else None,
              late_ge085_rate=len(late_frac)/n if n else None, late_ids=[r['id'] for r in late])
if __name__=='__main__':
  P=pro_rows(); res=dict(note=__doc__,pro=summ(P,'pro'),pro_rows=P)
  E=f'{ROOT}/protrans/research_1201/eval_late_handoff'
  for nm in ('dev27_d_base','dev27_j_base','fresh18_d_base','fresh18_j_base'):
    p=f'{E}/measure_{nm}.json'
    if os.path.exists(p): res[nm]=summ(ours(p),nm)
  json.dump(res,open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'inbass_position_1202.json'),'w'),indent=1)
  for k,v in res.items():
    if isinstance(v,dict) and 'set' in v: print({a:b for a,b in v.items() if a!='late_ids'}, v['late_ids'][:12])

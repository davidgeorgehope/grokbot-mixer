import json,os,sys,shutil
sys.path[:0]=['/workspace/mixes/protrans/replica','/workspace/mixes/protrans','/workspace/mixes/protrans/research_1202/drum_density']
import eval_highs_ovl as E
SX,M=E.SX,E.M
def render(pid,win,tag,outdir='/tmp/research_1203'):
    import st_pin
    os.environ['PROTRANS_SRC2']=st_pin.ensure_shadow()
    import paths,recreate
    os.chdir(paths.SRC2); sys.path.insert(0,paths.SRC2)
    import blend_bench as BB
    BB.SCR='/tmp/protrans_bench'; os.makedirs(BB.SCR,exist_ok=True)
    p={x['id']:x for x in M.DEV_PAIRS}[pid]
    os.environ['RIDEGATE_WIN']=json.dumps(win); os.environ.pop('BAND_EQ_PICK',None)
    rules=recreate.load_rules(); rules['HARD_FALLBACK']=0; rules.update(E.BASE_D)
    env=recreate.apply_rules(rules)
    dk,meta=BB.render(dict(fam='ridegate_live',win=win,env=env),p['a']['yt'],p['b']['yt'],tag)
    os.makedirs(outdir,exist_ok=True)
    shutil.copy(f'{BB.SCR}/{tag}.mp3',f'{outdir}/{tag}.mp3')
    json.dump(meta['trans'][0],open(f'{outdir}/{tag}_trans.json','w'),default=str)
    return meta
if __name__=='__main__':
    pid,win,tag=sys.argv[1],json.loads(sys.argv[2]),sys.argv[3]
    m=render(pid,win,tag); t=m['trans'][0]; print(tag,t['start_bar'],t['end_bar'],[k for k in t.keys()][:20])

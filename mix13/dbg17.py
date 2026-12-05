import json,sys,os,glob;sys.path.insert(0,'/workspace/mixes/src2');os.chdir('/workspace/mixes/src2')
import blend_gate as BG
P=json.load(open('plan_mix13_swf.json'));f='_bg_dbg17_plan.json';json.dump(P,open(f,'w'))
M=BG.dry_meta(f,'dbg17')
i=[k for k,t in enumerate(M['trans']) if t['a']=='cxS6yd0UAxw'][0];print('i',i,flush=True)
s0,s1=BG.clip_bounds(M,i);dk=BG.crop_decks(M,s0,s1);cm=BG.shift_meta(M,i,dk,s0,s1);key=BG.clip_key(cm,9.0,os.environ['NUDGE']);print('key',key,'bounds',s0,s1,flush=True)
name=f'{BG.CLIPS}/bg_{key}_c'
cmeta,rs=BG.render_clip(M,i,9.0,os.environ['NUDGE'],name);print('rendered',rs, sorted(glob.glob(name+'*')),flush=True)
G,Pt,tg,tp=BG.check_clip(name,os.environ['NUDGE']);print('G keys',list(G)[:5],str(G.get('error'))[-800:],flush=True)
print([x for x in Pt if x['status']!='pass'][:3],flush=True)

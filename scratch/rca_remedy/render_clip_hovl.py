import json,os,sys
sys.path.insert(0,'/workspace/mixes/src2'); os.chdir('/workspace/mixes/src2')
import blend_gate as BG
M=json.load(open('_bg_rcaremedy_hovl_dry_meta.json'))
i=[k for k,t in enumerate(M['trans']) if t['a']=='04459SswOpM'][0]
cm,secs=BG.render_clip(M,i,9.0,'nudge08_r9c.json','rca_remedy_hovl_clip')
print('rendered',round(secs),'s',{k:cm['trans'][0][k] for k in('start_bar','end_bar','swap_bar')},cm['clip'])

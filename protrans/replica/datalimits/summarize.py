import json,sys
d=json.load(open('/workspace/mixes/protrans/replica/datalimits/compare_dl.json'))
def u(x): return ' '.join(f"{k}={v['rate']:.2f}{'!' if v['above_pro'] else ''}" for k,v in x['options'].items() if k!='loop')
for part in ('dev27','fresh18'):
    print('==',part)
    for k,v in d.get(part,{}).items():
        ex=''
        if 'v1' in v: ex=f"v1 {v['v1']} v2 {v['v2']}"
        if 'v1_delta_ci' in v: ex+=f" | dv1 {v['v1_delta_ci']['mean']:+.2f} [{v['v1_delta_ci']['lo']:+.2f},{v['v1_delta_ci']['hi']:+.2f}] dv2 {v['v2_delta_ci']['mean']:+.2f} [{v['v2_delta_ci']['lo']:+.2f},{v['v2_delta_ci']['hi']:+.2f}] vs {v['baseline']}"
        if 'pro_err' in v: ex=f"pro_err {v['pro_err']} fade_err {v['fade_err']}"
        print(f"{k:13s} n={v['n']} {ex} | HF {v['hard_fails']} new {v['new_hard_fails']} cleared {v['cleared']}\n    usage: {u(v['usage'])}")
for part,r in d.get('pro_pass',{}).items():
    print('== pro_pass',part)
    for k,v in r['pickers_vs_pro'].items(): print(' ',k,v)
    print('  hc fails',r.get('hard_check_fails_by_arm'))

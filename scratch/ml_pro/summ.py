import json,sys,numpy as np
BAR=240/174
for name in sys.argv[1:]:
    d=json.load(open(f'{name}.gains.json')); tt=np.array(d['tt']); a=d['ml_line']['a']; b=d['ml_line']['b']
    print('==',name,'bands',list(d['gains']))
    sb=lambda t:(a*t+b-0.24)/BAR
    for band in ('all','low','bass'):
        if band not in d['gains']: continue
        ga=np.array(d['gains'][band]['a']); gp=np.array(d['gains'][band]['b'])
        ra=np.percentile(ga,95); rp=np.percentile(gp,95)
        pa=ga>=ra*10**(-12/20); pp=gp>=rp*10**(-12/20)
        print(band,'ML on from mix t %.1f (bar %.1f) to %.1f (bar %.1f); partner on from %.1f (ML bar %.1f) to %.1f'%(tt[pa][0],sb(tt[pa][0]),tt[pa][-1],sb(tt[pa][-1]),tt[pp][0],sb(tt[pp][0]),tt[pp][-1]))
    ga=np.array(d['gains']['all']['a']);gp=np.array(d['gains']['all']['b'])
    # coarse per-bar table every 4 bars of mix time
    step=4*BAR
    t=tt[0]
    print(' mixT  MLbar  ML_all  P_all  ML_low  P_low  ML_hat? ')
    while t<tt[-1]:
        m=(tt>=t)&(tt<t+step)
        if m.sum():
            f=lambda k,s:np.mean(np.array(d['gains'][k][s])[m]) if k in d['gains'] else float('nan')
            print('%6.1f %6.1f  %.2f  %.2f  %.2f  %.2f'%(t,sb(t),f('all','a'),f('all','b'),f('low','a'),f('low','b')))
        t+=step

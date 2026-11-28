from phase import *
for L in 'AB':
    y=load(f'../../deliver/protrans/daily_2026-11-28_{L}.mp3'); e,es,fps=kickenv(y)
    best=None
    for bpm in np.arange(170,178.01,0.05):
        T=60/bpm; p,s,f=phase(e,fps,T,0,40)
        if best is None or s>best[1]: best=(bpm,s)
    print(L,'bpm',best)
    T=60/best[0]
    for t0 in range(0,36,4):
        p,s,_=phase(e,fps,T,t0,t0+4); ps,ss,_=phase(es,fps,T,t0,t0+4)
        print(f' {t0:2d}-{t0+4:2d}s kick phase {p:.3f} ({s:.1f})  snare phase {ps:.3f} ({ss:.1f})')

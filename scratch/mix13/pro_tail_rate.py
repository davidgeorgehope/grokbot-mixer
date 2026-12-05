import json,glob,sys
sys.path.insert(0,'.'); import pro_exclusions
ex=pro_exclusions.excluded_ids(force=True)
n=f_raw=f_ex=0
for f in glob.glob('corpus_v2/features/*.json'):
    d=json.load(open(f))
    if d['id'] in ex or d.get('error') or not d.get('deck_levels'): continue
    a=d['deck_levels']['all']['a']; b=d['deck_levels']['all']['b']
    if len(a)<8: continue
    n+=1; ref=a[0]; raw=ex_=False
    for k in range(1,len(a)):
        if a[k-1]-ref>-20 and a[k]-a[k-1]<-6:
            raw=True
            phrase = (k%8==0 or k%8>=6)
            full = b[k] >= max(b[min(len(b)-1,k+4):] or [b[k]]) - 3
            if not (phrase and full): ex_=True
    f_raw+=raw; f_ex+=ex_
print(f'pros {n}  outgoing >6dB one-bar drop while audible: {f_raw/n:.1%}   after the phrase-exit exemption: {f_ex/n:.1%}')

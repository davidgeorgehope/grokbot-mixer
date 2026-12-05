"""Pro exit dumps: outgoing gain falls >6 dB in one bar while within 20 dB of its pre-blend level, lands >=20 dB under it and stays gone.
shy = incoming gain 4 bars later minus incoming gain at the dump bar (what test_outgoing_audio_tail_never_drops_abruptly's phrase-exit
exemption requires to be <= 3 dB). Pro deck_levels are fader-like gains (mix/source), so source dynamics are excluded: a conservative (lower) shy."""
import json,glob,sys,numpy as np
sys.path.insert(0,'.'); import pro_exclusions
ex=pro_exclusions.excluded_ids(force=True)
n=0;dumps=0;shy=[];shy_sil=[]
for f in glob.glob('corpus_v2/features/*.json'):
    d=json.load(open(f))
    if d['id'] in ex or d.get('error') or not d.get('deck_levels'): continue
    a=np.maximum(np.array(d['deck_levels']['all']['a'],float),-80); b=np.maximum(np.array(d['deck_levels']['all']['b'],float),-80)
    if len(a)<12: continue
    n+=1; ref=np.median(a[:4]); got=None
    for k in range(1,len(a)-2):
        if a[k-1]<=-60 or a[k-1]-ref<=-20: continue
        if a[k]-a[k-1]<-6 and a[k]-ref<=-20 and max(a[k:k+3])-ref<=-20: got=k
    if got is None or got+4>=len(b): continue
    dumps+=1; s=float(b[got+4]-b[got]); shy.append(s)
    if a[got]<=-60: shy_sil.append(s)
s=np.array(shy)
out=dict(n=n,exit_dump_rate=round(dumps/n,3),n_dumps=dumps,shy_pcts={p:round(float(np.percentile(s,p)),2) for p in (50,75,90,95)},
  frac_shy_over_3db=round(float(np.mean(s>3)),3),n_to_silence=len(shy_sil),shy_p95_to_silence=round(float(np.percentile(shy_sil,95)),2) if shy_sil else None)
print(json.dumps(out,indent=1))
json.dump(out,open('/workspace/mixes/protrans/results/tail_exit_shy_calib.json','w'),indent=1)

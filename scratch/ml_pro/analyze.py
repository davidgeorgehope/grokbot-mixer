import sys, json, os, numpy as np
sys.path.insert(0,'/workspace/mixes/protrans')
import score, version_match as VM, diagnose_gap as D
CC = VM.CC
SR=score.SR
def run(chunk, ml_src, partner_srcs, out, chunk_off):
    mix = score._load(chunk)
    ml = score._load(ml_src)
    Fm, Ft = CC.bandpow(mix), CC.bandpow(ml)
    hits,_ = CC.locate(Fm, Ft, chunk_s=6.0, hop_s=3.0)
    print('hits', None if hits is None else len(hits))
    h = hits[hits[:,3]>5]
    A = np.polyfit(h[:,1], h[:,0], 1)   # track_t = rate*mix_t + c
    print('rate,intercept', A, 'n hits', len(h), 'mix_t range', h[:,1].min(), h[:,1].max(), 'track_t range', h[:,0].min(), h[:,0].max())
    json.dump(dict(rate=float(A[0]),c=float(A[1]),hits=h.tolist()), open(out+'.hits.json','w'))
if __name__=='__main__':
    run(sys.argv[1], sys.argv[2], sys.argv[3:-2], sys.argv[-2], float(sys.argv[-1]))

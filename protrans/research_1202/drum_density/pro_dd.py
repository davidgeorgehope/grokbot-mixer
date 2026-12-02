"""Pro vs ours: drums-together fraction of the blend window (both source decks' drums within 8 dB of their p75 body,
the mix_simple.drums_on rule), on the same corpus rows band_eq's pack_v4 was fitted on (corpus_rows)."""
import json, os, sys, numpy as np
sys.path[:0] = ['/workspace/mixes/src2', '/workspace/mixes/protrans']
import band_eq as BE
ST = '/workspace/mixes/src2/st'
_D = {}
def drums_on(yt):
    if yt not in _D:
        fp = f'{ST}/{yt}.json'
        if not os.path.exists(fp): _D[yt] = None
        else:
            d = np.array(json.load(open(fp))['bar']['drums'], float); _D[yt] = d > np.percentile(d, 75) - 8
    return _D[yt]
rows = BE.corpus_rows()
FE = '/workspace/mixes/protrans/corpus_v2/features/'
out = []
for r in rows:
    f = json.load(open(FE + r['id'] + '.json'))
    ya, yb = f['track_a']['yt'], f['track_b']['yt']; da, db = drums_on(ya), drums_on(yb)
    k = r['k']; X = int(k['blend_bars']); pd = f['pro_decision']; off = k['blend_start'] - BE.PRE_BARS
    a0 = int(round(pd['outgoing_exit_bar'] + off)); b0 = int(round(pd['incoming_cue_bar'] + off))
    sa = f['track_a'].get('sections') or {}; sb = f['track_b'].get('sections') or {}
    secs = (BE._sec_at(sa, a0 + X / 2), BE._sec_at(sb, b0 + X / 2))
    dd = None
    if da is not None and db is not None and a0 >= 0 and b0 >= 0 and a0 + X <= len(da) and b0 + X <= len(db):
        dd = int(sum(da[a0 + j] and db[b0 + j] for j in range(X)))
    out.append(dict(id=r['id'], dj=r['dj'], X=X, dd=dd, osec=secs[0], isec=secs[1]))
json.dump(out, open('pro_dd.json', 'w'))
ok = [o for o in out if o['dd'] is not None]
print('rows', len(out), 'with st', len(ok))
for lo, hi in ((8, 11), (12, 20), (21, 40)):
    s = [o['dd'] / o['X'] for o in ok if lo <= o['X'] <= hi]
    if s: print(lo, hi, len(s), np.percentile(s, [25, 50, 75, 90]).round(2))

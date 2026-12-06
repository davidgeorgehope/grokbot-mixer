"""title -> yt id index (read-only sources) and per-row outgoing/incoming track ids for picker rows."""
import json, os, glob, re
PT = '/workspace/mixes/protrans'; ST = '/workspace/mixes/src2/st'
norm = lambda s: re.sub(r'[^a-z0-9]', '', (s or '').lower())
def title_index():
    T = {}
    for m in json.load(open(f'{PT}/corpus.json'))['mixes']:
        for t in m['tracks']:
            if t.get('source_yt'): T.setdefault(norm(t['title']), t['source_yt'])
    for p in glob.glob(f'{PT}/corpus_v2/features/*.json'):
        try: f = json.load(open(p))
        except Exception: continue
        for k in ('track_a', 'track_b'):
            t = f.get(k) or {}
            if t.get('yt') and t.get('title'): T.setdefault(norm(t['title']), t['yt'])
    return T
def row_ids(snapshot):
    T = title_index(); R = {}
    for l in open(snapshot):
        a = json.loads(l); R[a['id']] = (a['a']['yt'], a['b']['yt'])
    for k, d in json.load(open(f'{PT}/replica/protrans_decisions.json')).items():
        pa, pb = d['pair'].split(' -> ', 1); R[k] = (T.get(norm(pa)), T.get(norm(pb)))
    return R
if __name__ == '__main__':
    R = row_ids('/workspace/research-1206/w1119/accepted_snapshot.jsonl')
    pt = {k: v for k, v in R.items() if '__' in k and k.split('__')[0] in {x.rsplit('__',1)[0] for x in json.load(open(f'{PT}/replica/protrans_decisions.json'))}}
    has = lambda y: bool(y) and os.path.exists(f'{ST}/{y}.json')
    print('rows', len(R), 'out st cov', sum(has(v[0]) for v in R.values()), 'protrans', len(pt), 'protrans out cov', sum(has(v[0]) for v in pt.values()))

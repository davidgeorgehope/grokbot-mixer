"""Scan every corpus_v2 pro mix for MC dips -> results/mc_dips.json (merged from results/mc_parts/<video_id>.json).
Mixes whose audio is not on disk are re-downloaded to a temp dir and deleted after the scan."""
import os, sys, json, glob, time, subprocess, tempfile, shutil
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H)
import mc_dip, pro_anomaly
PARTS = os.path.join(H, 'results', 'mc_parts'); LOCAL = os.path.join(H, 'corpus_v2', 'work', 'mixes')
EXTRA = {'PZ6aQYEIqm0': '/workspace/mixes/mc/ctx/PZ6aQYEIqm0.m4a', '0yIOFIW4Eow': '/workspace/mixes/scratch/he_dl/0yIOFIW4Eow.m4a'}
LEGACY = {'wilkinson_boomtown2026': 'ifOtJV-xZ-U', 'ukf_hybrid_minds_liquid': 'Ea4ngKLPNMQ', 'hybrid_minds_ukf': 'Ea4ngKLPNMQ', 'hospital_joe_syntax_mix': 'zgKc7vQNrrE',
          'joe_syntax_hospital': 'zgKc7vQNrrE', 'netsky_hospital_classics': '0yIOFIW4Eow', 'maduk_liquicity_lunar2025': 'PZ6aQYEIqm0'}   # legacy_33 mix_id -> YouTube id (corpus.json urls); pola_bryson_puzzlewood has no known url -> unscanned
def vids():
    v = set()
    for f in ('accepted.jsonl', 'legacy_33.jsonl'):
        for l in open(os.path.join(H, 'corpus_v2', f)):
            r = json.loads(l); r.get('video_id') and v.add(r['video_id'])
    return sorted(v | set(LEGACY.values())) + [e for e in EXTRA if e not in set(LEGACY.values())]
def one(vid):
    out = os.path.join(PARTS, vid + '.json')
    if os.path.exists(out): return
    p = os.path.join(LOCAL, vid + '.m4a'); tmp = None
    if vid in EXTRA and os.path.exists(EXTRA[vid]): p = EXTRA[vid]
    if not os.path.exists(p):
        tmp = tempfile.mkdtemp(prefix='mcdl_', dir='/workspace/mixes/mc')
        r = subprocess.run(['yt-dlp', '-q', '-f', 'bestaudio[ext=m4a]/bestaudio', '-o', os.path.join(tmp, vid + '.%(ext)s'), 'https://www.youtube.com/watch?v=' + vid], capture_output=True, text=True)
        fs = glob.glob(os.path.join(tmp, vid + '.*')); p = fs[0] if fs else None
        if not p:
            json.dump(dict(err=(r.stderr or '')[-200:], dips=[]), open(out, 'w')); shutil.rmtree(tmp, True); return
    t = time.time(); y = mc_dip.decode(p); dips = mc_dip.detect(y); al = pro_anomaly.level_alerts(p)
    json.dump(dict(dur=round(len(y) / mc_dip.SR, 1), dips=dips, events=al['events'], tp=al.get('tp'), secs=round(time.time() - t, 1), src='local' if tmp is None else 'dl'), open(out, 'w'))
    if tmp: shutil.rmtree(tmp, True)
    print(vid, len(y) // mc_dip.SR, 'dips', len(dips), flush=True)
def merge():
    m = {os.path.basename(f)[:-5]: json.load(open(f)) for f in glob.glob(os.path.join(PARTS, '*.json'))}
    json.dump(dict(params=dict(DUCK_DB=mc_dip.DUCK_DB, DUCK_MIN_S=mc_dip.DUCK_MIN_S, DUCK_MAX_S=mc_dip.DUCK_MAX_S, SPEECH_MIN_S=mc_dip.SPEECH_MIN_S, CONTAIN_FRAC=mc_dip.CONTAIN_FRAC), mixes=m), open(mc_dip.OUT, 'w'), indent=1)
def main(args):
    os.makedirs(PARTS, exist_ok=True)
    if args and args[0] == 'merge': merge(); return
    V = vids(); k, n = (int(args[0]), int(args[1])) if args else (0, 1)
    for v in V[k::n]:
        try: one(v)
        except Exception as e: print('ERR', v, e, flush=True)
    merge()
if __name__ == '__main__': main(sys.argv[1:])

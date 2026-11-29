"""picks-only pass (JOINT_PICKER=1 + JOINT_LEN_DUMP) on the official 33 protrans pairs; /tmp outputs deleted"""
import json, os, sys, copy, glob
H = '/workspace/mixes/protrans/replica'; sys.path.insert(0, H); sys.path.insert(0, os.path.dirname(H))
W = os.path.join(H, 'nightly_1129_work')
os.environ['JOINT_LEN_DUMP'] = os.path.join(W, 'lendump_o33.jsonl')
import run_admitted_tune as T, paths
R = T.load_recs()
json.dump({f"{r['a']['yt']}>{r['b']['yt']}": r['mix_id'] for r in R}, open(os.path.join(W, 'mixmap_o33.json'), 'w'), indent=1)
if os.path.exists(os.environ['JOINT_LEN_DUMP']): os.remove(os.environ['JOINT_LEN_DUMP'])
base = json.load(open(paths.RULES)); base.update({'JOINT_PICKER': 1})
def one(a):
    i, rec = a
    import recreate
    tag = f'n29od_{i}'
    try:
        info = recreate.recreate(rec['a']['yt'], rec['b']['yt'], os.path.join(paths.LIB, rec['a']['yt'] + '.m4a'), os.path.join(paths.LIB, rec['b']['yt'] + '.m4a'),
                                 hint_a_played_sec=rec['window'].get('hint_a_played_sec'), rules=copy.deepcopy(base), tag=tag)
        return rec['id'], info['win']
    except Exception as ex:
        return rec['id'], f'ERR {ex}'
    finally:
        for f in glob.glob(f'/tmp/protrans_bench/{tag}*'):
            try: os.remove(f)
            except Exception: pass
from concurrent.futures import ProcessPoolExecutor
with ProcessPoolExecutor(3) as ex:
    print(dict(ex.map(one, list(enumerate(R)))))

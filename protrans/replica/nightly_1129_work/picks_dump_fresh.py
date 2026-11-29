"""picks-only pass (JOINT_PICKER=1 + JOINT_LEN_DUMP) on tonight's fresh pairs; /tmp outputs deleted"""
import json, os, sys, copy, glob
H = '/workspace/mixes/protrans/replica'; sys.path.insert(0, H); sys.path.insert(0, os.path.dirname(H))
W = os.path.join(H, 'nightly_1129_work')
os.environ['JOINT_LEN_DUMP'] = os.path.join(W, 'lendump_fresh.jsonl')
os.environ['EXTRA_SRC'] = os.path.join(W, 'fresh_src')
import eval_gate as E, paths
ids = set(json.load(open(os.path.join(W, 'fresh_ids.json'))))
R = [r for r in E.pairs() if r['id'] in ids]
json.dump({f"{r['a']}>{r['b']}": r['mix'] for r in R}, open(os.path.join(W, 'mixmap_fresh.json'), 'w'), indent=1)
if os.path.exists(os.environ['JOINT_LEN_DUMP']): os.remove(os.environ['JOINT_LEN_DUMP'])
base = json.load(open(paths.RULES)); base.update({'JOINT_PICKER': 1})
def one(a):
    i, rec = a
    import recreate
    tag = f'n29fd_{i}'
    try:
        info = recreate.recreate(rec['a'], rec['b'], rec['sa'], rec['sb'], hint_a_played_sec=rec['hint'], rules=copy.deepcopy(base), tag=tag)
        return rec['id'], info['win']
    except Exception as ex:
        return rec['id'], f'ERR {ex}'
    finally:
        for f in glob.glob(f'/tmp/protrans_bench/{tag}*'):
            try: os.remove(f)
            except Exception: pass
from concurrent.futures import ProcessPoolExecutor
with ProcessPoolExecutor(2) as ex:
    print(dict(ex.map(one, list(enumerate(R)))))

"""picks-only pass (JOINT_PICKER=1 + JOINT_LEN_DUMP) on dev-27 for the JOINT_LEN_QUOTA assignment; renders go to /tmp and are deleted"""
import json, os, sys
sys.path.insert(0, '/workspace/mixes/protrans/replica')
W = '/workspace/mixes/protrans/replica/nightly_1129_work'
os.environ['JOINT_LEN_DUMP'] = os.path.join(W, 'lendump_dev27.jsonl')
import measure_sx_n29 as S
from concurrent.futures import ProcessPoolExecutor
pairs = S.M.DEV_PAIRS
json.dump({f"{p['a']['yt']}>{p['b']['yt']}": p['id'].rsplit('__', 1)[0] for p in pairs}, open(os.path.join(W, 'mixmap_dev27.json'), 'w'), indent=1)
if os.path.exists(os.environ['JOINT_LEN_DUMP']): os.remove(os.environ['JOINT_LEN_DUMP'])
with ProcessPoolExecutor(3) as ex:
    picks = dict(ex.map(S._pick, [(p, 900 + i, {'JOINT_PICKER': 1}) for i, p in enumerate(pairs)]))
print({k: v.get('win') or v for k, v in picks.items()})

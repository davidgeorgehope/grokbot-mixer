"""Placement PNG for the 12-05 daily: pro (from pro_dec_36.json, read-only extract) + default + joint windows (from the key).
Uses a temp decisions file so protrans_decisions.json (read by ridegate_live) is not touched. Overwrites
deliver/protrans/diagnostics/daily_2026-12-05_provsours.{md,json,png}. Prints nothing about letters."""
import json, os, sys, tempfile
sys.path.insert(0, '/workspace/mixes/protrans')
import provsours
PICK = 'technimatic_liquicity2025__36'
D = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'pro_dec_36.json')))
k = json.load(open('/workspace/private/daily_2026-12-05_key.json'))
tf = tempfile.NamedTemporaryFile('w', suffix='.json', delete=False); json.dump({PICK: D}, tf); tf.close()
provsours.DEC = tf.name
try:
    r = provsours.make(PICK, 'daily_2026-12-05', {'default': list(k['default']['win']), 'joint': list(k['joint']['win'])})
finally:
    os.remove(tf.name)
print(open('/workspace/mixes/deliver/protrans/diagnostics/daily_2026-12-05_provsours.md').read())

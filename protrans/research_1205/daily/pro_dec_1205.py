"""Read-only: pro decisions for the 12-05 pick (extract_protrans.run_one), saved here only (not into protrans_decisions.json)."""
import json, sys
sys.path.insert(0, '/workspace/mixes/protrans'); sys.path.insert(0, '/workspace/mixes/protrans/replica')
import extract_protrans as E, run_admitted_tune as T, score
rec = {r['id']: r for r in T.load_recs()}['technimatic_liquicity2025__36']
d = E.run_one(rec)
json.dump(d, open('/workspace/mixes/protrans/research_1205/daily/pro_dec_36.json', 'w'), default=str, indent=1)
print({k: d.get(k) for k in ('in_entry_clip_bar','out_gone_clip_bar','bass_swap_clip_bar','in_bar_at_entry','out_bar_at_entry','out_bar_at_gone','in_bar_at_swap','overlap_bars','swap_after_entry','error')}, 'BAR_SEC', score.BAR_SEC)
print('all_b', d.get('curves',{}).get('all_b')); print('all_a', d.get('curves',{}).get('all_a'))

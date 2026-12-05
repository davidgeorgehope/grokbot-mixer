"""2026-12-04 daily round. Pick technimatic_liquicity2025__46 (Technimatic - Only Dreamers (ft. Zara Kershaw) ->
Technimatic - Where It Begins): admitted 12-04 via admit.process_mix (ingest_technimatic2.py; also admitted __36, __44).
__46 chosen over __36/__44 because both its sources are official uploads (Liquicity / Technimatic channels); __36 A and
__44 B are fan uploads. base b1204_base = current rules.json (RIDEGATE_EE on since 12-03) on the 38-pair cohort.
Candidates: 12-03 list minus ridegate_ee (now default) plus VOC_LEARNED (11-29 flag, shared by both engines)."""
import os, sys
sys.path.insert(0, '/workspace/mixes/protrans')
import daily_round
CANDS = [
    ('data_limits', {'DATA_LIMITS': 1}),
    ('section_exit', {'SECTION_EXIT': 1}),
    ('linger_guard', {'LINGER_GUARD': 1}),
    ('linger_shift', {'LINGER_SHIFT': 1}),
    ('exitpos', {'EXITPOS': 1}),
    ('band_eq_late_handoff', {'BAND_EQ_LATE_HANDOFF': 1}),
    ('band_eq_highs_ovl', {'BAND_EQ_HIGHS_OVL': 1}),
    ('voc_learned', {'VOC_LEARNED': 1}),
    ('hint_005', {'hint_weight': 0.05}),
    ('length_pref_8', {'length_pref': 8}),
    ('length_pref_32', {'length_pref': 32}),
    ('near_hint_48', {'near_hint_bars': 48}),
    ('bass_swap_1', {'BASS_SWAP_BARS': 1}),
    ('bass_swap_2', {'BASS_SWAP_BARS': 2}),
    ('swap_pos_005', {'SWAP_POS': 0.05}),
    ('high_ofs_4', {'HIGH_OFS': 4}),
]
daily_round.main('technimatic_liquicity2025__46', 'b1204_base', CANDS)

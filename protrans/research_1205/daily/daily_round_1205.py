"""2026-12-05 daily round. Pick technimatic_liquicity2025__36 (Chase & Status - Take Me Away -> Technimatic - Everlasting):
next unused admitted TRAIN in load_recs order (admitted 12-04 via admit.process_mix, research_1204/daily/ingest_technimatic2.py;
remaining unused admitted TRAIN after this: __44). A source is a fan upload (5gbrown) but oEmbed-live and admitted through
the version gate. base b1205_base = current rules.json (unchanged since 12-03) re-scored fresh because src2 engine files
(seesaw, blend_gate, plan_search, repair, breakdown_holes) changed after the 12-04 base. Candidates: same list as 12-04."""
import os, sys
sys.path.insert(0, '/workspace/mixes/protrans')
import daily_round
CANDS = [
    ('data_limits', {'DATA_LIMITS': 1}), ('section_exit', {'SECTION_EXIT': 1}), ('linger_guard', {'LINGER_GUARD': 1}),
    ('linger_shift', {'LINGER_SHIFT': 1}), ('exitpos', {'EXITPOS': 1}), ('band_eq_late_handoff', {'BAND_EQ_LATE_HANDOFF': 1}),
    ('band_eq_highs_ovl', {'BAND_EQ_HIGHS_OVL': 1}), ('voc_learned', {'VOC_LEARNED': 1}), ('hint_005', {'hint_weight': 0.05}),
    ('length_pref_8', {'length_pref': 8}), ('length_pref_32', {'length_pref': 32}), ('near_hint_48', {'near_hint_bars': 48}),
    ('bass_swap_1', {'BASS_SWAP_BARS': 1}), ('bass_swap_2', {'BASS_SWAP_BARS': 2}), ('swap_pos_005', {'SWAP_POS': 0.05}),
    ('high_ofs_4', {'HIGH_OFS': 4}),
]
daily_round.main('technimatic_liquicity2025__36', 'b1205_base', CANDS)

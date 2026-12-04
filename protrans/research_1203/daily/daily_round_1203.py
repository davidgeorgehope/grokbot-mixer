"""2026-12-03 daily round. Pick technimatic_liquicity2025__31 (Technimatic - Shifting Sands -> Technimatic - Secret Smile):
the only unused admitted TRAIN pair (admitted 12-02 via admit.process_mix, research_1202/daily/ingest_technimatic.py).
base b1203_base = current rules.json on the 35-pair cohort (rules_env.py and replica/joint_picker.py changed 12-02 12:40,
after b1202_base, so it is not reused). Candidates: the 12-02 r1+r2 general knobs minus LEVEL_COMP / EARLY_EXIT (cannot run
with BAND_EQ by design) plus BAND_EQ_HIGHS_OVL (12-02 research flag, off by default). Same gate as daily_round.main."""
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
    ('hint_005', {'hint_weight': 0.05}),
    ('length_pref_8', {'length_pref': 8}),
    ('near_hint_48', {'near_hint_bars': 48}),
    ('ridegate_ee', {'RIDEGATE_EE': 1}),
    ('bass_swap_1', {'BASS_SWAP_BARS': 1}),
    ('bass_swap_2', {'BASS_SWAP_BARS': 2}),
    ('swap_pos_005', {'SWAP_POS': 0.05}),
    ('high_ofs_4', {'HIGH_OFS': 4}),
]
daily_round.main('technimatic_liquicity2025__31', 'b1203_base', CANDS)

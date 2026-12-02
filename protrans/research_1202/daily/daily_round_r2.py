"""2026-12-02 r2: r1 (9 window/exit knobs) all left the pick at 20.42 (ridegate_live keeps its own window).
r2 = general knobs that reach the ridegate path or the render (same family as 11-29 r2). Same gate as daily_round.main."""
import os, sys
sys.path.insert(0, '/workspace/mixes/protrans')
import daily_round
CANDS = [
    ('ridegate_ee', {'RIDEGATE_EE': 1}),
    ('bass_swap_1', {'BASS_SWAP_BARS': 1}),
    ('bass_swap_2', {'BASS_SWAP_BARS': 2}),
    ('swap_pos_005', {'SWAP_POS': 0.05}),
    ('lcr', {'LEVEL_COMP': 1, 'LEVEL_COMP_RATE': 2.5}),
    ('early_exit', {'EARLY_EXIT': 1}),
    ('high_ofs_4', {'HIGH_OFS': 4}),
]
daily_round.main('technimatic_liquicity2025__04', 'b1202_base', CANDS)

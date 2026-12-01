# Mix 12 full-mix env: live default engine (simple_crossfader), FADE=tail.
# Do not enable research flags. BAND_EQ pack_v4 + incoming-bass timing is on by default
# (rollback would be BAND_EQ_OFF=1; do not set that). DECK_SEP=adaptive is the live separator default.
# This is the default-engine path, not the ML/joint picker.
export STRUCT=1 FADE=tail LOOP32=0 ECHO_MAX=2 PREF_W=0 PREFW=0 SWAP_PHRASE=1 HIGH_SWAP=1 BASS_SWAP_BARS=3 HIGH_OFS=8 LINGERW=0.15
export CRATE_FILE=/workspace/mixes/mix12/crate.txt PAIR_TABLE=pair_table_12.json
unset PSKILL PSDBG
export LX=0
# Keep research / picker flags off even if a parent shell exported them.
unset BAND_EQ_LEN_PACK BAND_EQ_NEVER_RIDE BAND_EQ_LATE_HANDOFF BAND_EQ_ADAPTIVE BAND_EQ_PACK
unset DATA_LIMITS SECTION_EXIT JOINT_LEN_QUOTA JOINT_PICKER JOINT_V24LB RANKER PRO_FADE
# Live pack is pack_v4. Set it explicitly so a leaked BAND_EQ_PACK/BAND_EQ_ADAPTIVE cannot silently select v5.
# 2026-12-01 09:45 render-mix12 gate ran band_eq_v5_adaptive (X1 fader.inn.centre_rel). Rollback: unset BAND_EQ_PACK.
export BAND_EQ_PACK=/workspace/mixes/protrans/replica/band_eq/pack_v4
# Do not set BAND_EQ, BAND_EQ_OFF, or DECK_SEP — live defaults stand.

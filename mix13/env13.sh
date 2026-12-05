# Mix 13 full-mix env = Mix 12 live default engine (simple_crossfader), FADE=tail, BAND_EQ pack_v4 (explicit), DECK_SEP adaptive (code default).
# Ridegate picker with RIDEGATE_EE is the code default (not set here). Never pack_v5, never late_in_bass, no research flags.
export STRUCT=1 FADE=tail LOOP32=0 ECHO_MAX=2 PREF_W=0 PREFW=0 SWAP_PHRASE=1 HIGH_SWAP=1 BASS_SWAP_BARS=3 HIGH_OFS=8 LINGERW=0.15
export CRATE_FILE=/workspace/mixes/mix13/crate.txt PAIR_TABLE=pair_table_13.json
unset PSKILL PSDBG
export LX=0
unset BAND_EQ_LEN_PACK BAND_EQ_NEVER_RIDE BAND_EQ_LATE_HANDOFF BAND_EQ_ADAPTIVE BAND_EQ_PACK BAND_EQ_OFF BAND_EQ DECK_SEP RIDEGATE_EE
unset DATA_LIMITS SECTION_EXIT JOINT_LEN_QUOTA JOINT_PICKER JOINT_V24LB RANKER PRO_FADE LATE_IN_BASS BAND_EQ_LATE_IN_BASS
export BAND_EQ_PACK=/workspace/mixes/protrans/replica/band_eq/pack_v4
export MASTER_TP_TARGET=-1.2
export NUDGE=nudge08_r9c.json
export PYTHONPATH=/workspace/mixes/src2:/workspace/mixes/src/tests:/workspace/mixes/src/build_qa PYTHONUNBUFFERED=1
workers() { local a; a=$(( $(awk '/MemAvailable:/ {print $2}' /proc/meminfo) / 1024 )); local w=$(( (a - 3000) / 2500 )); [ "$w" -lt 1 ] && w=1; [ "$w" -gt 2 ] && w=2; echo $w; }
# Same as the Mix 12 gate/repair/render (render12.sh, repair12r1*.sh): the clip gate judges beat alignment at the release test's own
# 10 ms (checks.TOL_DRIFT_MS, guard 0), not 7 ms. The full render's test_mixdown_beats_aligned_every_overlap_bar is still the judge.
export GATE_ALIGN_GUARD_MS=0

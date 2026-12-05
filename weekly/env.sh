# Weekly mix live engine env (was mix13/env13.sh; Mix 13 shipped on exactly this). Sourced by weekly/run_env.sh only, never in a $( ) subshell:
# the Mix 13 env bug was a gate run whose env had been loaded inside $(...) and so never reached python (wk.py checks WK_ENV in every child).
# Engine: simple_crossfader, FADE=tail, BAND_EQ pack_v4 (explicit), DECK_SEP adaptive and ridegate+RIDEGATE_EE are code defaults.
# Hard rules: never pack_v5, never late_in_bass, MASTER_TP_TARGET=-1.2, no research flags.
export STRUCT=1 FADE=tail LOOP32=0 ECHO_MAX=2 PREF_W=0 PREFW=0 SWAP_PHRASE=1 HIGH_SWAP=1 BASS_SWAP_BARS=3 HIGH_OFS=8 LINGERW=0.15
unset PSKILL PSDBG
export LX=0
unset BAND_EQ_LEN_PACK BAND_EQ_NEVER_RIDE BAND_EQ_LATE_HANDOFF BAND_EQ_ADAPTIVE BAND_EQ_PACK BAND_EQ_OFF BAND_EQ DECK_SEP RIDEGATE_EE
unset DATA_LIMITS SECTION_EXIT JOINT_LEN_QUOTA JOINT_PICKER JOINT_V24LB RANKER PRO_FADE LATE_IN_BASS BAND_EQ_LATE_IN_BASS TAIL_SHY_LEGACY
export BAND_EQ_PACK=/workspace/mixes/protrans/replica/band_eq/pack_v4
export MASTER_TP_TARGET=-1.2
export NUDGE=nudge08_r9c.json
export PYTHONPATH=/workspace/mixes/src2:/workspace/mixes/src/tests:/workspace/mixes/src/build_qa PYTHONUNBUFFERED=1
# The clip gate judges beat alignment at the release test's own 10 ms (guard 0), as the Mix 12/13 gates did.
export GATE_ALIGN_GUARD_MS=0
export WK_ENV=live-v1

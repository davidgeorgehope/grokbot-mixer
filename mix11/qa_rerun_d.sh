#!/usr/bin/env bash
# Mix 11 post-render QA re-run on the existing mix11_d render (ab.json restored): full pytest, same invocation as render10.sh.
cd /workspace/mixes/src2; . ../mix10/env10.sh
export CRATE_FILE=/workspace/mixes/mix10/crate_r5.txt PAIR_TABLE=pair_table_10r6.json NUDGE=nudge08_r9c.json BLEND_AUDIO_GATE=1 MIX_NAME=mix11_d PYTHONPATH=/workspace/mixes/src2:/workspace/mixes/src/tests:/workspace/mixes/src/build_qa
MIX_NAME=mix11_d MIX_MP3=mix11_d.mp3 MIX_WAV=/workspace/mixes/src2/mix11_d_master.wav python3 -m pytest -q -p no:cacheprovider ../src/tests ../src/build_qa > guard_mix11_d/pytest_rerun.log 2>&1; rc=$?; tail -4 guard_mix11_d/pytest_rerun.log; exit $rc

#!/usr/bin/env bash
# Dev-27 arms still missing after dl-eval-1128: (1) joint with the no-fallback default (the old j0 dev arm ran under the legacy fallback: its picks
# were computed before joint_picker.py changed at 09:58 ET), (2) SECTION_EXIT alone on the default engine (sx-eval-1128 died at the 08:38 box restart).
# Waits for dl-fresh-fix-1128 (same slot), 2 workers, lowest priority so the Mix 11 repair keeps the box.
set -uo pipefail
cd /workspace/mixes
while grep -q '^running' jobs/dl-fresh-fix-1128.status 2>/dev/null; do sleep 30; done
cd protrans/replica
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1
unset PICKER_STYLE_GATED PICKER_STYLE_GATED_MAP PICKER_INJECT_CS PICKER_WIN RIDEGATE_OFF DATA_LIMITS_OFF JOINT_PICKER_OFF JOINT_FALLBACK
ARM_DELTA='{"JOINT_PICKER":1}' PFW=2 nice -n 19 python3 measure_sx_1128.py j0nf
ARM_DELTA='{"SECTION_EXIT":1}' PFW=2 nice -n 19 python3 measure_sx_1128.py r1
python3 compare_dl.py > /dev/null; echo DEVDONE

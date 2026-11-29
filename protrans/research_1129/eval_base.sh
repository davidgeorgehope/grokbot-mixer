#!/usr/bin/env bash
# 2026-11-29 midnight research: fresh like-for-like default cohort (rules.json as is; never written)
set -euo pipefail
cd /workspace/mixes/src2
python3 ../protrans/eval_cohort.py b1129_base
python3 ../protrans/eval_tailexit.py b1129_base
echo BASEDONE

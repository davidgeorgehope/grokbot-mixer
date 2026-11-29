#!/usr/bin/env bash
# gate -> length quota -> gate -> final plan (joint picker, no default fallback). Pass JOBS to change parallelism.
cd /workspace/mixes/src2 && . ../mix11ml/env.sh
P=plan_mix11_ml0.json; D=mix11ml_dec.json; G=${GAIN:-8.5}; J=${JOBS:-4}
python3 joint_plan.py gate $P $D $G $J || exit $?
python3 joint_plan.py quota $P $D $G $J || exit $?
python3 joint_plan.py gate $P $D $G $J || exit $?
python3 joint_plan.py final $P $D plan_mix11_ml.json

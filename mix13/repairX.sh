#!/usr/bin/env bash
# usage: repairX.sh TAG MIN_LEN LAUNCH  - repair src2/plan_mix13_s3.json (21 tracks, all in the analysed table) for its 3 real gate fails,
# with repair.py's audio gate and MIN_LEN; then the full clip gate on the result. LAUNCH=1: on pass copy to plan_mix13.json, .gate_pass, launch the chain.
# LAUNCH=0 (e.g. the 59-min candidate awaiting the listener's OK): only writes plan_mix13_TAG.json + mix13/ready_TAG.json, never launches.
set -uo pipefail
TAG=$1 ML=$2 LAUNCH=$3; R=/workspace/mixes; M=$R/mix13; J=$R/jobs
cd $R/src2; . $M/env13.sh
export CRATE_FILE=$M/crate_repair.txt PAIR_TABLE=$R/src2/pair_table_13.json SEESAW_BANFILE=$M/window_ban.json BLEND_AUDIO_GATE=1 FORCE_AUDIO_IF_SHORT=1 MIN_LEN=$ML OMP_NUM_THREADS=1
CUL=${CUL:-GgG1Cd9zITE>K6dMmz0jLcI:beat_aligned,5gFutO20uKA>9HglCFlxxuY:N1,TdPvpzw2KKw>1WOi5IRuO7Y:N1}
echo "repair $TAG MIN_LEN=$ML start $(date -Is)"
python3 -u repair.py --plan ${PLAN_IN:-plan_mix13_s3.json} --out plan_mix13_$TAG.json --culprit "$CUL" --budget-s ${REPAIR_BUDGET_S:-3000} --max-dry 60 --table $PAIR_TABLE --crate $CRATE_FILE --tag m13$TAG; rc=$?
echo "repair rc=$rc $(date -Is)"; [ $rc = 0 ] && [ -s plan_mix13_$TAG.json ] || exit 1
PFW=$(workers) python3 $M/gateX.py $R/src2/plan_mix13_$TAG.json $M/gate_$TAG.json g13$TAG || exit 2
python3 -c "import json;P=json.load(open('plan_mix13_$TAG.json'));print('tracks',len(P))"
echo "{\"plan\":\"src2/plan_mix13_$TAG.json\",\"min_len\":$ML,\"gate\":\"pass\",\"at\":\"$(date -Is)\"}" > $M/ready_$TAG.json
if [ "$LAUNCH" = 1 ] && [ -f $M/.gate_pass ]; then echo "another repair already passed and launched - not launching"; elif [ "$LAUNCH" = 1 ]; then cp plan_mix13_$TAG.json plan_mix13.json; touch $M/.gate_pass; cd $R && bash $J/mix13_chain.sh launch; fi

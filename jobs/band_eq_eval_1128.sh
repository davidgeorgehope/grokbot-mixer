#!/usr/bin/env bash
# BAND_EQ eval (2026-11-28): dev-27 + fresh-18, both engines, BAND_EQ off/on, then A/B clips. Waits for the render slot:
# nothing else 'running' in jobs/*.status (Mix 11 ML gate/render, other evals), no daily routine.
set -uo pipefail
cd /workspace/mixes
ml_quiet(){ local f; f=$(ls -t jobs/*mix11ml*.status 2>/dev/null | head -1); [ -z "$f" ] && return 0; grep -q '^done' "$f" && [ $(( $(date +%s) - $(stat -c %Y "$f") )) -ge 900 ]; }
live(){ local l=${1%.status}.log; [ -f "$l" ] && [ $(( $(date +%s) - $(stat -c %Y "$l") )) -lt 1800 ]; }   # 'running' with a log touched in 30 min (box restores leave stale 'running')
busy(){ local f; for f in $(grep -l '^running' jobs/*.status); do [ "$f" = jobs/band-eq-eval-1128.status ] && continue; live "$f" && echo -n "$f "; done; }
free_slot(){ ml_quiet || return 1; [ -z "$(busy)" ] && ! pgrep -f "daily_round|daily_diag|run_daily" >/dev/null; }
while ! free_slot; do echo "waiting for render slot $(date +%T) (busy: $(busy); mix11ml quiet: $(ml_quiet && echo yes || echo no))"; sleep 90; done
echo "slot free $(date)"
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1
unset PICKER_STYLE_GATED PICKER_STYLE_GATED_MAP PICKER_INJECT_CS PICKER_WIN RIDEGATE_OFF DATA_LIMITS_OFF JOINT_PICKER_OFF BAND_EQ BAND_EQ_OFF BAND_EQ_PICK
KEEP=protrans/replica/band_eq/ab_src; mkdir -p $KEEP
keep(){ cp /tmp/protrans_bench/n28$1_*.mp3 /tmp/protrans_bench/n28$1_*_meta.json $KEEP/ 2>/dev/null; echo "kept $(ls $KEEP | grep -c n28$1_) files for $1"; }
cd protrans/replica
# smoke: one pair through both BAND_EQ paths; abort before burning the slot if the wiring errors
for a in b1s j1bs; do d='{"BAND_EQ":1}'; [ $a = j1bs ] && d='{"JOINT_PICKER":1,"BAND_EQ":1}'
  ONLY_N=1 ARM_DELTA="$d" PFW=1 python3 measure_sx_1128.py $a || exit 2
  python3 -c "import json,sys;d=json.load(open('joint_work/measure_dev27_sx_$a.json'));e=[r for r in d['rows'] if 'error' in r]+[{'pick':v} for v in d['picks'].values() if 'error' in v];print('smoke $a',d['summary'],e);sys.exit(1 if e else 0)" || exit 3
done
BASE_ARM=1 PFW=3 python3 measure_sx_1128.py b0 && (cd /workspace/mixes && keep sx_b0)
ARM_DELTA='{"BAND_EQ":1}' PFW=3 python3 measure_sx_1128.py b1 && (cd /workspace/mixes && keep sx_b1)
ARM_DELTA='{"JOINT_PICKER":1}' PFW=3 python3 measure_sx_1128.py j0b
ARM_DELTA='{"JOINT_PICKER":1,"BAND_EQ":1}' PFW=3 python3 measure_sx_1128.py j1b
export EXTRA_SRC=/tmp/ridegate_fresh_src WORKERS=3
export ONLY="$(python3 -c 'import json; pp=json.load(open("/workspace/mixes/protrans/replica/nightly_1126_work/picker_1126_fresh.json"))["per_pair"]; print(",".join(p["id"] for p in pp))')"
rm -f gate_ckpt/n1128f_beq0.jsonl gate_ckpt/n1128f_beq1.jsonl gate_ckpt/n1128f_beqj0.jsonl gate_ckpt/n1128f_beqj1.jsonl
python3 eval_gate.py 'n1128f_beq0={}' 'n1128f_beq1={"BAND_EQ":1}' 'n1128f_beqj0={"JOINT_PICKER":1}' 'n1128f_beqj1={"JOINT_PICKER":1,"BAND_EQ":1}'
python3 band_eq/make_ab.py
echo ALLDONE

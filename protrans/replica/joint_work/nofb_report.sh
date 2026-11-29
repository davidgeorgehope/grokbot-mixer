#!/usr/bin/env bash
# Report-only eval of the joint picker's new no-fallback default on dev-27 + fresh 18.
# dl-eval-1128's j0 arm straddled the 09:58 ET switch (dev27 j0 = old rule, fresh j0 = unclear), j1/j2 are no-fallback + SX(+DL),
# so two clean arms are added here: nf0 = JOINT_PICKER (no-fallback, new default) and lg0 = JOINT_PICKER + JOINT_FALLBACK=1.
# Waits for dl-eval-1128 and the repair/render jobs first (never competes for the render slot), then renders.
cd /workspace/mixes
busy(){ grep -q '^running' jobs/dl-eval-1128.status jobs/render-mix11-d2.status jobs/repair-mix11-d2.status jobs/render-mix11-d.status 2>/dev/null; }
while busy; do echo "waiting $(date +%T)"; sleep 120; done
cd protrans/replica
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1
unset PICKER_STYLE_GATED PICKER_STYLE_GATED_MAP PICKER_INJECT_CS PICKER_WIN RIDEGATE_OFF DATA_LIMITS_OFF JOINT_PICKER_OFF JOINT_FALLBACK
ARM_DELTA='{"JOINT_PICKER":1}' PFW=3 python3 measure_sx_1128.py nf0
ARM_DELTA='{"JOINT_PICKER":1,"JOINT_FALLBACK":1}' PFW=3 python3 measure_sx_1128.py lg0
export EXTRA_SRC=/tmp/ridegate_fresh_src WORKERS=3
export ONLY="$(python3 -c 'import json; pp=json.load(open("/workspace/mixes/protrans/replica/nightly_1126_work/picker_1126_fresh.json"))["per_pair"]; print(",".join(p["id"] for p in pp))')"
rm -f gate_ckpt/n1128f_nf0.jsonl gate_ckpt/n1128f_lg0.jsonl
python3 eval_gate.py 'n1128f_nf0={"JOINT_PICKER":1}' 'n1128f_lg0={"JOINT_PICKER":1,"JOINT_FALLBACK":1}'
for a in nf0 lg0 j1 j2; do
  echo "== $a vs default =="; python3 compare_joint.py joint_work/measure_dev27_sx_$a.json gate_ckpt/n1128f_$a.jsonl joint_work/compare_nofb_$a.json | python3 -c "import json,sys;d=json.load(sys.stdin);print(json.dumps({k:{kk:vv for kk,vv in v.items() if kk!='changed_wins'} for k,v in d.items()},indent=1))"
done
echo "== actual joint_src in the no-fallback dev27 arms =="; python3 - <<'P'
import json,collections
for a in ('nf0','lg0','j1','j2'):
    p=json.load(open(f'joint_work/measure_dev27_sx_{a}.json'))['picks']
    print(a, dict(collections.Counter(((v.get('rg') or {}).get('joint_src')) for v in p.values())))
P

#!/bin/bash
# After voc-fill-1129: two-arm official measure on dev27 (VOC_LEARNED off vs on).
# Fresh18 can be added the same way once this arm is green. Uses existing measure_sx_n29.py.
# One worker (PFW=1) to stay inside box RAM.
set -euo pipefail
cd /workspace/mixes
cov=protrans/results/voc_overlap_fill_coverage.json
if [[ ! -f $cov ]]; then
  echo "no coverage stamp; run fill_voc first" >&2; exit 1
fi
python3 - <<'PY'
import json,sys
c=json.load(open('/workspace/mixes/protrans/results/voc_overlap_fill_coverage.json'))
# official measure uses the n1121 pin overlay, so pin coverage is what matters
if c.get('pin_both',0) < c['n']:
    print(f"pin coverage {c['pin_both']}/{c['n']} incomplete", file=sys.stderr); sys.exit(1)
print(f"pin coverage {c['pin_both']}/{c['n']} ok")
PY
export PFW="${PFW:-1}"
# baseline: voc data present, current hand VOCPEN/VPEN + zero-bar ban
BASE_ARM=1 ARM_DELTA='{}' python3 protrans/replica/measure_sx_n29.py vocbase
# learned
ARM_DELTA='{"VOC_LEARNED":1}' python3 protrans/replica/measure_sx_n29.py voclearn
echo "wrote joint_work/measure_dev27_sx_vocbase.json and measure_dev27_sx_voclearn.json"

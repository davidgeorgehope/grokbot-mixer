#!/usr/bin/env bash
cd /workspace/mixes
for s in $(python3 -c "import json;print(' '.join(json.load(open('he/blind/boundaries.json'))))"); do
  [ -f he/results/$s.json ] && [ "$s" != "set_4463x" ] && { echo skip $s; continue; }
  python3 he/harness_blind.py $s 2>&1 | grep -v Warning | tail -3 || exit 1
done
echo ALL_DONE

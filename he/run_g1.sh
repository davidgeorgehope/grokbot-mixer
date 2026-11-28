#!/usr/bin/env bash
cd /workspace/mixes
for s in $(python3 -c "import json;print(' '.join(json.load(open('he/blind/boundaries.json'))))"); do python3 he/g1_dist.py $s 2>&1 | grep -v Warning | tail -1; done; echo G1_DONE

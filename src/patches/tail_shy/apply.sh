#!/usr/bin/env bash
# Tail-test phrase-exit exemption on the incoming deck's APPLIED level (issue #66). Usage: apply.sh apply|revert|status
# apply refuses if the live test file is neither orig.py nor new.py (someone else changed it). Rollback at runtime: TAIL_SHY_LEGACY=1.
set -euo pipefail
D=$(cd "$(dirname "$0")" && pwd); LIVE=/workspace/mixes/src/build_qa/test_release_structure_tail.py
CAL=/workspace/mixes/protrans/results/tail_exit_shy_calib.json
case "${1:-status}" in
  apply)  [ -s $CAL ] || { echo "missing $CAL"; exit 1; }
          if cmp -s $LIVE $D/new.py; then echo "already applied"; exit 0; fi
          cmp -s $LIVE $D/orig.py || { echo "live test changed since staging - refusing"; exit 1; }
          cp $D/new.py $LIVE.tmp && mv $LIVE.tmp $LIVE && echo "applied (TAIL_SHY_DB=$(python3 -c "import json;print(json.load(open('$CAL'))['shy_pcts']['95'])"))";;
  revert) cmp -s $LIVE $D/new.py || { echo "live is not new.py - refusing"; exit 1; }
          cp $D/orig.py $LIVE.tmp && mv $LIVE.tmp $LIVE && echo reverted;;
  status) if cmp -s $LIVE $D/new.py; then echo applied; elif cmp -s $LIVE $D/orig.py; then echo staged-not-applied; else echo "live differs from both"; fi;;
esac

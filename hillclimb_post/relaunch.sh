#!/usr/bin/env bash
# Hourly watch: restart the DJ-49 post-climb job (hc2-post) if it is not running and PORT.json has no final verdict. Idempotent.
cd /workspace/mixes
python3 - <<'PY' && exit 0
import json,sys
try: P=json.load(open('hillclimb_post/state/PORT.json'))
except Exception: sys.exit(1)
sys.exit(0 if P.get('verdict',{}).get('status') not in (None,'pending') else 1)
PY
pgrep -f 'hillclimb_post/post_climb.py' >/dev/null && { echo "hc2-post alive"; exit 0; }
setsid -f nohup jobs/runjob.sh hc2-post python3 hillclimb_post/post_climb.py >/dev/null 2>&1 < /dev/null
echo "relaunched hc2-post"

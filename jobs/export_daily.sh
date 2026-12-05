#!/bin/bash
# Daily blind-clip export. Default: pro vs default (A/B). DAILY_JOINT_ARM=1 adds the joint arm.
# Required env: DATE PICK PRO_T0
# DAILY_DRY=1: write clips + key under DAILY_OUT (default /tmp/daily_export_dry) and stop.
#   Does not copy to iCloud or Drive, and does not append protrans/log.jsonl.
set -euo pipefail
export PYTHONUNBUFFERED=1
cd /workspace/mixes
: "${DATE:?}" "${PICK:?}" "${PRO_T0:?}"
# DAILY_JOINT_ARM=1 opts the joint arm back in (off by default).
if [ "${DAILY_DRY:-0}" = 1 ] || [ "${DRY_RUN:-0}" = 1 ]; then
  export DAILY_DRY=1
  export DAILY_OUT="${DAILY_OUT:-/tmp/daily_export_dry}"
  mkdir -p "$DAILY_OUT"
fi
python3 protrans/daily_export.py "$PICK" "$DATE" "$PRO_T0"
if [ "${DAILY_DRY:-0}" = 1 ]; then
  echo "DRY_OK key=$DAILY_OUT/daily_${DATE}_key.json" >&2
  exit 0
fi
echo "EXPORT_OK set DAILY_DRY=1 to skip delivery, or use the date-specific iCloud/Drive wrapper." >&2

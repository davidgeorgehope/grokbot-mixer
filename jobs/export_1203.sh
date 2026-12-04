#!/bin/bash
# Daily 2026-12-03 blind clip export. PREF_W stays 0.
# pro_blend_start_s=0: incoming is already in at pro clip t=0 (in_entry_clip_bar=0;
# clip starts 24s before the listed chapter, but the pro blend began earlier).
set -euo pipefail
export PREF_W=0
export PYTHONUNBUFFERED=1
cd /workspace/mixes
exec python3 protrans/daily_export.py technimatic_liquicity2025__31 2026-12-03 0.0

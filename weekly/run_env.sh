#!/usr/bin/env bash
# usage: run_env.sh <cmd...>  - source weekly/env.sh in THIS process, then exec the command (the only way weekly stages get the live env)
set -euo pipefail
. /workspace/mixes/weekly/env.sh
# WK_BAND_EQ_PACK: an ML run's ported curve pack (wk.py ml_env); never pack_v5 (render.sh refuses it in meta)
if [ -n "${WK_BAND_EQ_PACK:-}" ]; then case "$WK_BAND_EQ_PACK" in *pack_v5*) echo "run_env: refusing pack_v5"; exit 2;; esac; export BAND_EQ_PACK="$WK_BAND_EQ_PACK"; fi
exec "$@"

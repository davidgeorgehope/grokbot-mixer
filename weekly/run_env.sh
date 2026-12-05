#!/usr/bin/env bash
# usage: run_env.sh <cmd...>  - source weekly/env.sh in THIS process, then exec the command (the only way weekly stages get the live env)
set -euo pipefail
. /workspace/mixes/weekly/env.sh
exec "$@"

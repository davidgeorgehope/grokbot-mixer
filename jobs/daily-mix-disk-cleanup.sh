#!/usr/bin/env bash
# Wrapper so the reusable cleanup can be invoked by the name used in ops notes.
# Default is dry-run; pass --apply to delete. See daily-mix-disk-cleanup.py.
set -euo pipefail
exec python3 /workspace/mixes/jobs/daily-mix-disk-cleanup.py "$@"

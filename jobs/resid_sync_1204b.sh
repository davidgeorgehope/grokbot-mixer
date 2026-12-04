#!/usr/bin/env bash
# waits for the mix12 worker of resid_sync_1204 (keeps total W=2), then runs flam pairs + dev27 held-out renders
while kill -0 942234 2>/dev/null; do sleep 5; done
cd /workspace/mixes/protrans/research_1204
python3 run_list.py eval/rs_flam.json flam/joe_syntax_hospital__11_meta.json flam/joe_syntax_hospital__12_meta.json
python3 run_list.py eval/rs_dev27.json $(ls /tmp/protrans_bench/*_meta.json | grep -v _dry_)

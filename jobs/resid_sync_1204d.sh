#!/usr/bin/env bash
cd /workspace/mixes/protrans/research_1204
python3 run_list.py /workspace/mixes/protrans/research_1204/eval/rs_flam.json /workspace/mixes/protrans/research_1204/flam/joe_syntax_hospital__11_meta.json /workspace/mixes/protrans/research_1204/flam/joe_syntax_hospital__12_meta.json
python3 run_list.py /workspace/mixes/protrans/research_1204/eval/rs_dev27.json $(ls /tmp/protrans_bench/*_meta.json | grep -v _dry_)

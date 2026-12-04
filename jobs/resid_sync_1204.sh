#!/usr/bin/env bash
# RESID_SYNC eval (research 2026-12-04): Mix 12 + Mix 11 (default, ML) rendered blends. W=2.
cd /workspace/mixes/protrans/research_1204; mkdir -p eval
python3 resid_sync.py /workspace/mixes/src2/mix12_meta.json eval/rs_mix12.json > eval/mix12.log 2>&1 &
python3 resid_sync.py /workspace/mixes/src2/mix11_d_meta.json eval/rs_mix11_d.json > eval/mix11_d.log 2>&1 && \
python3 resid_sync.py /workspace/mixes/src2/mix11_ml_meta.json eval/rs_mix11_ml.json > eval/mix11_ml.log 2>&1
wait

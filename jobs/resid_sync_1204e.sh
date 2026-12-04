#!/usr/bin/env bash
# RESID_SYNC after-nudge re-measure on the 'clash' blends found in the resid_sync_1204 logs (abs paths fixed). W=1.
cd /workspace/mixes/protrans/research_1204
python3 resid_sync.py /workspace/mixes/src2/mix12_meta.json /workspace/mixes/protrans/research_1204/eval/rs_mix12_clash.json 10,18 && \
python3 resid_sync.py /workspace/mixes/src2/mix11_d_meta.json /workspace/mixes/protrans/research_1204/eval/rs_mix11_d_clash.json 8,13,14

#!/usr/bin/env bash
# one-shot: wait for the current mix13 chain run to end, then relaunch it (idempotent launch; picks up the repair step). Exits after one relaunch.
J=/workspace/mixes/jobs
while grep -q '^running' $J/mix13-chain.status 2>/dev/null; do sleep 30; done
sleep 5; bash $J/mix13_chain.sh launch

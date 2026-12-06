#!/usr/bin/env bash
set -e; cd "$(dirname "$0")"
for s in 20261119 1 2 3 4; do for a in base nov novc; do
  for set in cv protrans; do CVW=2 nice -n 10 python3 run.py $a $s $set | grep -v '^fold'; done
done; done
echo ALLDONE

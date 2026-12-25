#!/bin/bash
# Fits the locked model on the corrected training data and scores the fresh test, ONCE. "bash big2/open_test.sh lock" stops before the test.
set -euo pipefail
cd "$(dirname "$0")/.."; export OMP_NUM_THREADS=1; T=/tmp/big2-data; mkdir -p $T
[ -e big2/result.json ] && { echo "The test has already been opened: big2/result.json"; exit 1; }
git fetch -q origin swarm-retrain-data pdf-lab-data
for k in 0 1 2 3 4 5 6 7; do git show origin/swarm-retrain-data:part-$k.jsonl.gz > $T/part-$k.jsonl.gz; done   # stops here if a part is missing
git show origin/swarm-retrain-data:lists/summary.json > $T/summary.json
git show origin/pdf-lab-data:big-20261223-1503.jsonl.gz > $T/first.jsonl.gz
node big2/features.js $T/all.json $T/first.jsonl.gz $T/part-*.jsonl.gz > $T/counts.txt
python3 - $T/all.json $T/train.json $T/fresh.json <<'P'
import json, sys
R = json.load(open(sys.argv[1])); json.dump([r for r in R if r["src"] != "fresh"], open(sys.argv[2], "w")); json.dump([r for r in R if r["src"] == "fresh"], open(sys.argv[3], "w"))
P
[ -e big2/locked.pkl ] || python3 big2/model.py lock $T/train.json $T/summary.json big2/locked.pkl | tee big2/lock.txt
[ "${1:-}" = lock ] && exit 0
cat $T/counts.txt; python3 big2/model.py test big2/locked.pkl $T/fresh.json $T/first.jsonl.gz big2/result.json | tee big2/result.txt

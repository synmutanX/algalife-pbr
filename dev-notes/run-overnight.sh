#!/usr/bin/env bash
# run-overnight.sh — runs omp one task at a time until dev-notes/TASKS.md is done.
# Usage (from the repo root): bash dev-notes/run-overnight.sh [max_runs]
set -u
MAX_RUNS="${1:-16}"
mkdir -p logs
PROMPT="$(cat dev-notes/.overnight/prompt.txt)"
stall=0

for ((i = 1; i <= MAX_RUNS; i++)); do
  open=$(grep -cE '^\s*- \[ \]' dev-notes/TASKS.md || true)
  if [ "$open" -eq 0 ]; then echo "All tasks finished." | tee -a logs/runner.log; break; fi

  before=$(sha256sum dev-notes/TASKS.md | cut -d' ' -f1)
  stamp=$(date +%Y%m%d-%H%M%S)
  echo "[$stamp] run $i of $MAX_RUNS — $open task(s) open" | tee -a logs/runner.log

  omp -p "$PROMPT" 2>&1 | tee "logs/run-$i-$stamp.log"

  after=$(sha256sum dev-notes/TASKS.md | cut -d' ' -f1)
  if [ "$before" = "$after" ]; then stall=$((stall + 1)); else stall=0; fi
  if [ "$stall" -ge 2 ]; then
    echo "No progress in 2 runs in a row — stopping so it doesn't burn credit." | tee -a logs/runner.log
    break
  fi
done
echo "Runner ended at $(date)" | tee -a logs/runner.log

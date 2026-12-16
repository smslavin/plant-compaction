#!/bin/zsh
# Compaction for the three budgets, one after another (classifier caches are per directory).
set -e
cd "$(dirname "$0")"
for b in 50 25 10; do
  frac=$(python3 -c "print($b/100)")
  echo "=== budget $b% ==="
  PYTHONUNBUFFERED=1 uv run python run.py --out results/b$b --budget $frac --workers 10 compact --reps 5
done
echo SWEEP_COMPACT_DONE

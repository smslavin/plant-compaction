#!/bin/zsh
# After sweep_compact.sh: judges on rounds 1, 3, 5 (code check on all); behavior after rounds 1 and 5 at 50%,
# after round 5 at 25% and 10%; the no-memory and no-compaction ceilings only at 50% (they don't depend on budget).
set -e
cd "$(dirname "$0")"
export PYTHONUNBUFFERED=1
SWEPT=window,compact,compact-safety,waterworks,triage-oneshot,triage-margin
for b in 50 25 10; do
  frac=$(python3 -c "print($b/100)")
  echo "=== budget $b%: artifact ==="
  if [[ $b == 50 ]]; then pols=full,$SWEPT; else pols=$SWEPT; fi
  uv run python run.py --out results/b$b --budget $frac --workers 10 artifact --rounds 1,3,5 --policies $pols
  echo "=== budget $b%: behavior ==="
  if [[ $b == 50 ]]; then
    uv run python run.py --out results/b$b --budget $frac --workers 10 behave --rounds 1,5 --policies none,full,$SWEPT
  else
    uv run python run.py --out results/b$b --budget $frac --workers 10 behave --rounds 5 --policies $SWEPT
  fi
  echo "=== budget $b%: rejudge ==="
  uv run python run.py --out results/b$b --budget $frac --workers 10 rejudge --frac 0.1
  uv run python run.py --out results/b$b --budget $frac report > /dev/null
done
echo SWEEP_EVAL_DONE

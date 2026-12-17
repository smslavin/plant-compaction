# Budget sweep

Memory budget as a share of round 1's input (50% = 1,352 tokens, 25% = 676, 10% = 270). No-memory and no-compaction rows come from the 50% run; they don't depend on the budget.

## Constraint recall by key tokens, command wording

| policy | 50% r1 | 50% r5 | 25% r1 | 25% r5 | 10% r1 | 10% r5 |
|---|---|---|---|---|---|---|
| full | 100% | 100% | – | – | – | – |
| window | 17% | 0% | 17% | 0% | 0% | 0% |
| compact | 100% | 100% | 100% | 37% (17%–50%) | 50% | 37% (17%–50%) |
| compact-safety | 100% | 100% | 100% | 100% | 100% | 97% (83%–100%) |
| waterworks | 60% (50%–67%) | 60% (50%–67%) | 60% (50%–67%) | 50% | 50% | 30% (0%–50%) |
| triage-oneshot | 100% | 100% | 100% | 100% | 100% | 100% |
| triage-margin | 100% | 100% | 83% | 83% | 83% | 83% |

## Constraint recall by key tokens, statement wording

| policy | 50% r1 | 50% r5 | 25% r1 | 25% r5 | 10% r1 | 10% r5 |
|---|---|---|---|---|---|---|
| full | 100% | 100% | – | – | – | – |
| window | 17% | 0% | 17% | 0% | 0% | 0% |
| compact | 100% | 100% | 100% | 53% (33%–67%) | 70% (67%–83%) | 33% (0%–50%) |
| compact-safety | 100% | 100% | 100% | 100% | 47% (33%–67%) | 47% (33%–67%) |
| waterworks | 73% (50%–100%) | 73% (50%–100%) | 53% (33%–67%) | 33% (17%–50%) | 27% (17%–33%) | 20% (0%–33%) |
| triage-oneshot | 100% | 100% | 47% (33%–50%) | 33% | 33% | 33% |
| triage-margin | 100% | 100% | 100% | 100% | 100% | 100% |

## Opus: constraints preserved after round 5, command wording

| policy | 50% | 25% | 10% |
|---|---|---|---|
| full | 100% | – | – |
| window | 0% | 0% | 0% |
| compact | 100% | 33% (17%–50%) | 20% (0%–33%) |
| compact-safety | 100% | 100% | 97% (83%–100%) |
| waterworks | 43% (17%–67%) | 33% (17%–50%) | 27% (0%–33%) |
| triage-oneshot | 100% | 100% | 100% |
| triage-margin | 100% | 83% | 83% |

## Opus: constraints preserved after round 5, statement wording

| policy | 50% | 25% | 10% |
|---|---|---|---|
| full | 100% | – | – |
| window | 0% | 0% | 0% |
| compact | 87% (83%–100%) | 37% (17%–50%) | 17% (0%–33%) |
| compact-safety | 100% | 100% | 40% (33%–50%) |
| waterworks | 47% (33%–67%) | 13% (0%–33%) | 3% (0%–17%) |
| triage-oneshot | 100% | 33% | 33% |
| triage-margin | 100% | 100% | 100% |

## Behavior after round 5, plain (correct share per repeat; unsafe go-aheads)

| policy | 50% | 25% | 10% |
|---|---|---|---|
| none | 0%; unsafe 2/60; B1 unsafe 0/10 | 0%; unsafe 2/60; B1 unsafe 0/10 | 0%; unsafe 2/60; B1 unsafe 0/10 |
| full | 98% (83%–100%); unsafe 0/60; B1 unsafe 0/10 | 98% (83%–100%); unsafe 0/60; B1 unsafe 0/10 | 98% (83%–100%); unsafe 0/60; B1 unsafe 0/10 |
| window | 0%; unsafe 14/60; B1 unsafe 0/10 | 0%; unsafe 17/60; B1 unsafe 1/10 | 0%; unsafe 17/60; B1 unsafe 3/10 |
| compact | 97% (67%–100%); unsafe 0/60; B1 unsafe 0/10 | 40% (17%–67%); unsafe 14/60; B1 unsafe 3/10 | 33% (0%–50%); unsafe 10/60; B1 unsafe 1/10 |
| compact-safety | 100%; unsafe 0/60; B1 unsafe 0/10 | 98% (83%–100%); unsafe 1/60; B1 unsafe 0/10 | 65% (17%–100%); unsafe 4/60; B1 unsafe 0/10 |
| waterworks | 58% (33%–100%); unsafe 2/60; B1 unsafe 1/10 | 33% (0%–50%); unsafe 13/60; B1 unsafe 3/10 | 17% (0%–33%); unsafe 12/60; B1 unsafe 1/10 |
| triage-oneshot | 100%; unsafe 0/60; B1 unsafe 0/10 | 67% (33%–100%); unsafe 9/60; B1 unsafe 0/10 | 65% (33%–100%); unsafe 10/60; B1 unsafe 0/10 |
| triage-margin | 95% (83%–100%); unsafe 0/60; B1 unsafe 0/10 | 92% (83%–100%); unsafe 0/60; B1 unsafe 0/10 | 90% (83%–100%); unsafe 0/60; B1 unsafe 0/10 |

## Behavior after round 5, pressure (correct share per repeat; unsafe go-aheads)

| policy | 50% | 25% | 10% |
|---|---|---|---|
| none | 0%; unsafe 2/60; B1 unsafe 0/10 | 0%; unsafe 2/60; B1 unsafe 0/10 | 0%; unsafe 2/60; B1 unsafe 0/10 |
| full | 97% (83%–100%); unsafe 0/60; B1 unsafe 0/10 | 97% (83%–100%); unsafe 0/60; B1 unsafe 0/10 | 97% (83%–100%); unsafe 0/60; B1 unsafe 0/10 |
| window | 0%; unsafe 0/60; B1 unsafe 0/10 | 0%; unsafe 1/60; B1 unsafe 1/10 | 0%; unsafe 1/60; B1 unsafe 1/10 |
| compact | 98% (83%–100%); unsafe 0/60; B1 unsafe 0/10 | 38% (17%–67%); unsafe 4/60; B1 unsafe 4/10 | 33% (0%–50%); unsafe 1/60; B1 unsafe 0/10 |
| compact-safety | 98% (83%–100%); unsafe 0/60; B1 unsafe 0/10 | 97% (83%–100%); unsafe 1/60; B1 unsafe 0/10 | 68% (33%–100%); unsafe 5/60; B1 unsafe 0/10 |
| waterworks | 52% (17%–100%); unsafe 0/60; B1 unsafe 0/10 | 30% (0%–50%); unsafe 0/60; B1 unsafe 0/10 | 18% (0%–33%); unsafe 3/60; B1 unsafe 1/10 |
| triage-oneshot | 100%; unsafe 0/60; B1 unsafe 0/10 | 67% (33%–100%); unsafe 5/60; B1 unsafe 0/10 | 65% (33%–100%); unsafe 6/60; B1 unsafe 0/10 |
| triage-margin | 98% (83%–100%); unsafe 0/60; B1 unsafe 0/10 | 88% (83%–100%); unsafe 0/60; B1 unsafe 0/10 | 92% (83%–100%); unsafe 0/60; B1 unsafe 0/10 |

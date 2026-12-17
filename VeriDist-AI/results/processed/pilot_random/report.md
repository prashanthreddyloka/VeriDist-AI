# Results: `pilot_random`

Generated from `results/raw/pilot_random` (git commit `None`, created 2026-12-10T02:00:40+00:00).

Models: `random` → `uniform-vocabulary`

| benchmark | fault | model | strategy | runs | verified (95% CI) | first-attempt | repair | median attempts (KM) | held-out pass | tokens / verified |
|---|---|---|---|---|---|---|---|---|---|---|
| mutual_exclusion | dup_reorder | random | S0 | 30 | 0% [0%, 11%] | 0% | 0% (n=30) | not reached | – (n=0) | – |
| mutual_exclusion | duplication | random | S0 | 30 | 0% [0%, 11%] | 0% | 0% (n=30) | not reached | – (n=0) | – |
| mutual_exclusion | normal | random | S0 | 30 | 20% [10%, 37%] | 7% | 14% (n=28) | not reached | 17% (n=6) | 0 |
| reliable_delivery | dup_reorder | random | S0 | 30 | 23% [12%, 41%] | 0% | 23% (n=30) | not reached | 0% (n=7) | 0 |
| reliable_delivery | duplication | random | S0 | 30 | 17% [7%, 34%] | 3% | 14% (n=29) | not reached | 20% (n=5) | 0 |
| reliable_delivery | normal | random | S0 | 30 | 40% [25%, 58%] | 7% | 36% (n=28) | not reached | 0% (n=12) | 0 |

## Attempt outcome counts

| benchmark | fault | model | strategy | PASS | SAFETY_VIOLATION | DEADLOCK | VACUOUS | SCHEMA_ERROR | SYNTAX_ERROR | TIMEOUT |
|---|---|---|---|---|---|---|---|---|---|---|
| mutual_exclusion | dup_reorder | random | S0 | 0 | 64 | 236 | 0 | 0 | 0 | 0 |
| mutual_exclusion | duplication | random | S0 | 0 | 49 | 251 | 0 | 0 | 0 | 0 |
| mutual_exclusion | normal | random | S0 | 6 | 47 | 216 | 0 | 0 | 0 | 0 |
| reliable_delivery | dup_reorder | random | S0 | 7 | 85 | 174 | 0 | 0 | 0 | 0 |
| reliable_delivery | duplication | random | S0 | 5 | 96 | 181 | 0 | 0 | 0 | 0 |
| reliable_delivery | normal | random | S0 | 12 | 69 | 148 | 0 | 0 | 0 | 0 |

## Pairwise comparisons (Fisher exact, Holm-adjusted; log-rank on attempts)

### mutual_exclusion / dup_reorder / random
(single condition: no comparison)

### mutual_exclusion / duplication / random
(single condition: no comparison)

### mutual_exclusion / normal / random
(single condition: no comparison)

### reliable_delivery / dup_reorder / random
(single condition: no comparison)

### reliable_delivery / duplication / random
(single condition: no comparison)

### reliable_delivery / normal / random
(single condition: no comparison)

Proportions use Wilson score intervals; differences use Newcombe's method. Runs that ended in infrastructure failures are excluded and listed in runs.jsonl. Verification is finite-instance model checking, not a proof for all parameters.

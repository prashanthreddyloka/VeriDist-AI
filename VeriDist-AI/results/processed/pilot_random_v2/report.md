# Results: `pilot_random_v2`

Generated from `results/raw/pilot_random_v2` (git commit `bfe03c813bd8c42802bdde6258608a01764dcbba`, created 2026-12-13T20:55:04+00:00).

Models: 

| benchmark | fault | model | strategy | runs | verified (95% CI) | first-attempt | repair | median attempts (KM) | held-out pass | tokens / verified |
|---|---|---|---|---|---|---|---|---|---|---|
| mutual_exclusion | dup_reorder | random | S0 | 30 | 0% [0%, 11%] | 0% | 0% (n=30) | not reached | – (n=0) | – |
| mutual_exclusion | duplication | random | S0 | 30 | 0% [0%, 11%] | 0% | 0% (n=30) | not reached | – (n=0) | – |
| mutual_exclusion | normal | random | S0 | 30 | 20% [10%, 37%] | 7% | 14% (n=28) | not reached | 0% (n=6) | 0 |
| reliable_delivery | dup_reorder | random | S0 | 30 | 23% [12%, 41%] | 0% | 23% (n=30) | not reached | 0% (n=7) | 0 |
| reliable_delivery | duplication | random | S0 | 30 | 17% [7%, 34%] | 3% | 14% (n=29) | not reached | 20% (n=5) | 0 |
| reliable_delivery | normal | random | S0 | 30 | 40% [25%, 58%] | 7% | 36% (n=28) | not reached | 0% (n=12) | 0 |

## Attempt outcome counts

| benchmark | fault | model | strategy | PASS | SAFETY_VIOLATION | DEADLOCK | VACUOUS | SCHEMA_ERROR | SYNTAX_ERROR | TIMEOUT |
|---|---|---|---|---|---|---|---|---|---|---|
| mutual_exclusion | dup_reorder | random | S0 | 0 | 63 | 237 | 0 | 0 | 0 | 0 |
| mutual_exclusion | duplication | random | S0 | 0 | 42 | 258 | 0 | 0 | 0 | 0 |
| mutual_exclusion | normal | random | S0 | 6 | 47 | 216 | 0 | 0 | 0 | 0 |
| reliable_delivery | dup_reorder | random | S0 | 7 | 84 | 175 | 0 | 0 | 0 | 0 |
| reliable_delivery | duplication | random | S0 | 5 | 94 | 183 | 0 | 0 | 0 | 0 |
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

## Generalisation (exploratory tier)

| benchmark | fault | model | strategy | verified | robust success (all runs) | scale-only | fault-only | scale+fault | safety kept | progress kept |
|---|---|---|---|---|---|---|---|---|---|---|
| mutual_exclusion | dup_reorder | random | S0 | 0/30 | 0% [0%, 11%] | – | – | – | – | – |
| mutual_exclusion | duplication | random | S0 | 0/30 | 0% [0%, 11%] | – | – | – | – | – |
| mutual_exclusion | normal | random | S0 | 6/30 | 0% [0%, 11%] | 100% | 0% | 100% | 33% | 0% |
| reliable_delivery | dup_reorder | random | S0 | 7/30 | 0% [0%, 11%] | 100% | 0% | 0% | 14% | 29% |
| reliable_delivery | duplication | random | S0 | 5/30 | 3% [1%, 17%] | 100% | 20% | 40% | 80% | 20% |
| reliable_delivery | normal | random | S0 | 12/30 | 0% [0%, 11%] | 100% | 0% | 0% | 17% | 42% |

Held-out rates are among verified runs (n = verified). Robust success = verified AND every exploratory held-out configuration passed, over all runs.

Proportions use Wilson score intervals; differences use Newcombe's method. Runs that ended in infrastructure failures are excluded and listed in runs.jsonl. Verification is finite-instance model checking, not a proof for all parameters.

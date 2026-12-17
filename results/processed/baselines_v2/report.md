# Results: `baselines_v2`

Generated from `results/raw/baselines_v2` (git commit `9c9bb931e75356675e1f6c75dd058804ca3921c2`, created 2026-12-13T22:46:36+00:00).

Models: 

| benchmark | fault | model | strategy | runs | verified (95% CI) | first-attempt | repair | median attempts (KM) | held-out pass | tokens / verified |
|---|---|---|---|---|---|---|---|---|---|---|
| mutual_exclusion | dup1_reorder | cex_local_search | S0 | 30 | 0% [0%, 11%] | 0% | 0% (n=30) | not reached | – (n=0) | – |
| mutual_exclusion | dup1_reorder | random | S0 | 30 | 0% [0%, 11%] | 0% | 0% (n=30) | not reached | – (n=0) | – |
| reliable_delivery | dup1_reorder | cex_local_search | S0 | 30 | 17% [7%, 34%] | 3% | 14% (n=29) | not reached | 20% (n=5) | 0 |
| reliable_delivery | dup1_reorder | random | S0 | 30 | 30% [17%, 48%] | 3% | 28% (n=29) | not reached | 0% (n=9) | 0 |

## Attempt outcome counts

| benchmark | fault | model | strategy | PASS | SAFETY_VIOLATION | DEADLOCK | VACUOUS | SCHEMA_ERROR | SYNTAX_ERROR | TIMEOUT |
|---|---|---|---|---|---|---|---|---|---|---|
| mutual_exclusion | dup1_reorder | cex_local_search | S0 | 0 | 73 | 227 | 0 | 0 | 0 | 0 |
| mutual_exclusion | dup1_reorder | random | S0 | 0 | 54 | 246 | 0 | 0 | 0 | 0 |
| reliable_delivery | dup1_reorder | cex_local_search | S0 | 5 | 75 | 188 | 0 | 0 | 0 | 0 |
| reliable_delivery | dup1_reorder | random | S0 | 9 | 81 | 159 | 0 | 0 | 0 | 0 |

## Pairwise comparisons (Fisher exact, Holm-adjusted; log-rank on attempts)

### mutual_exclusion / dup1_reorder / cex_local_search
(single condition: no comparison)

### mutual_exclusion / dup1_reorder / random
(single condition: no comparison)

### reliable_delivery / dup1_reorder / cex_local_search
(single condition: no comparison)

### reliable_delivery / dup1_reorder / random
(single condition: no comparison)

## Generalisation (exploratory tier)

| benchmark | fault | model | strategy | verified | robust success (all runs) | scale-only | fault-only | scale+fault | safety kept | progress kept |
|---|---|---|---|---|---|---|---|---|---|---|
| mutual_exclusion | dup1_reorder | cex_local_search | S0 | 0/30 | 0% [0%, 11%] | – | – | – | – | – |
| mutual_exclusion | dup1_reorder | random | S0 | 0/30 | 0% [0%, 11%] | – | – | – | – | – |
| reliable_delivery | dup1_reorder | cex_local_search | S0 | 5/30 | 3% [1%, 17%] | 100% | 20% | 40% | 80% | 20% |
| reliable_delivery | dup1_reorder | random | S0 | 9/30 | 0% [0%, 11%] | 100% | 0% | 0% | 33% | 44% |

Held-out rates are among verified runs (n = verified). Robust success = verified AND every exploratory held-out configuration passed, over all runs.

Proportions use Wilson score intervals; differences use Newcombe's method. Runs that ended in infrastructure failures are excluded and listed in runs.jsonl. Verification is finite-instance model checking, not a proof for all parameters.

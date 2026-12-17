# Results: `baselines_cex_v2`

Generated from `results/raw/baselines_cex_v2` (git commit `9c9bb931e75356675e1f6c75dd058804ca3921c2`, created 2026-12-13T22:55:58+00:00).

Models: 

| benchmark | fault | model | strategy | runs | verified (95% CI) | first-attempt | repair | median attempts (KM) | held-out pass | tokens / verified |
|---|---|---|---|---|---|---|---|---|---|---|
| mutual_exclusion | dup_reorder | cex_local_search | S0 | 30 | 3% [1%, 17%] | 0% | 3% (n=30) | not reached | 100% (n=1) | 0 |
| mutual_exclusion | duplication | cex_local_search | S0 | 30 | 3% [1%, 17%] | 3% | 0% (n=29) | not reached | 100% (n=1) | 0 |
| mutual_exclusion | normal | cex_local_search | S0 | 30 | 17% [7%, 34%] | 0% | 17% (n=30) | not reached | 0% (n=5) | 0 |
| reliable_delivery | dup_reorder | cex_local_search | S0 | 30 | 17% [7%, 34%] | 0% | 17% (n=30) | not reached | 0% (n=5) | 0 |
| reliable_delivery | duplication | cex_local_search | S0 | 30 | 23% [12%, 41%] | 13% | 12% (n=26) | not reached | 29% (n=7) | 0 |
| reliable_delivery | normal | cex_local_search | S0 | 30 | 20% [10%, 37%] | 3% | 17% (n=29) | not reached | 0% (n=6) | 0 |

## Attempt outcome counts

| benchmark | fault | model | strategy | PASS | SAFETY_VIOLATION | DEADLOCK | VACUOUS | SCHEMA_ERROR | SYNTAX_ERROR | TIMEOUT |
|---|---|---|---|---|---|---|---|---|---|---|
| mutual_exclusion | dup_reorder | cex_local_search | S0 | 1 | 70 | 221 | 0 | 0 | 0 | 0 |
| mutual_exclusion | duplication | cex_local_search | S0 | 1 | 53 | 237 | 0 | 0 | 0 | 0 |
| mutual_exclusion | normal | cex_local_search | S0 | 5 | 39 | 239 | 0 | 0 | 0 | 0 |
| reliable_delivery | dup_reorder | cex_local_search | S0 | 5 | 56 | 210 | 0 | 0 | 0 | 0 |
| reliable_delivery | duplication | cex_local_search | S0 | 7 | 80 | 161 | 0 | 0 | 0 | 0 |
| reliable_delivery | normal | cex_local_search | S0 | 6 | 70 | 204 | 0 | 0 | 0 | 0 |

## Pairwise comparisons (Fisher exact, Holm-adjusted; log-rank on attempts)

### mutual_exclusion / dup_reorder / cex_local_search
(single condition: no comparison)

### mutual_exclusion / duplication / cex_local_search
(single condition: no comparison)

### mutual_exclusion / normal / cex_local_search
(single condition: no comparison)

### reliable_delivery / dup_reorder / cex_local_search
(single condition: no comparison)

### reliable_delivery / duplication / cex_local_search
(single condition: no comparison)

### reliable_delivery / normal / cex_local_search
(single condition: no comparison)

## Generalisation (exploratory tier)

| benchmark | fault | model | strategy | verified | robust success (all runs) | scale-only | fault-only | scale+fault | safety kept | progress kept |
|---|---|---|---|---|---|---|---|---|---|---|
| mutual_exclusion | dup_reorder | cex_local_search | S0 | 1/30 | 3% [1%, 17%] | 100% | 100% | 100% | 100% | 100% |
| mutual_exclusion | duplication | cex_local_search | S0 | 1/30 | 3% [1%, 17%] | 100% | 100% | 100% | 100% | 100% |
| mutual_exclusion | normal | cex_local_search | S0 | 5/30 | 0% [0%, 11%] | 100% | 0% | 100% | 60% | 0% |
| reliable_delivery | dup_reorder | cex_local_search | S0 | 5/30 | 0% [0%, 11%] | 100% | 0% | 0% | 40% | 20% |
| reliable_delivery | duplication | cex_local_search | S0 | 7/30 | 7% [2%, 21%] | 100% | 29% | 29% | 43% | 43% |
| reliable_delivery | normal | cex_local_search | S0 | 6/30 | 0% [0%, 11%] | 100% | 0% | 33% | 17% | 33% |

Held-out rates are among verified runs (n = verified). Robust success = verified AND every exploratory held-out configuration passed, over all runs.

Proportions use Wilson score intervals; differences use Newcombe's method. Runs that ended in infrastructure failures are excluded and listed in runs.jsonl. Verification is finite-instance model checking, not a proof for all parameters.

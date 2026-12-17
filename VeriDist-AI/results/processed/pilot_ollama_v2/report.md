# Results: `pilot_ollama_v2`

Generated from `results/raw/pilot_ollama_v2` (git commit `54fe4b07aed5c44004291f03010292d3ef5ec418`, created 2026-12-14T16:54:41+00:00).

Models: 

| benchmark | fault | model | strategy | runs | verified (95% CI) | first-attempt | repair | median attempts (KM) | held-out pass | tokens / verified |
|---|---|---|---|---|---|---|---|---|---|---|
| mutual_exclusion | dup1_reorder | qwen3b | S0 | 1 | 0% [0%, 79%] | 0% | 0% (n=1) | not reached | – (n=0) | – |
| mutual_exclusion | dup1_reorder | qwen3b | S1 | 1 | 0% [0%, 79%] | 0% | 0% (n=1) | not reached | – (n=0) | – |
| mutual_exclusion | dup1_reorder | qwen3b | S2 | 1 | 0% [0%, 79%] | 0% | 0% (n=1) | not reached | – (n=0) | – |
| mutual_exclusion | dup1_reorder | qwen3b | S3 | 1 | 0% [0%, 79%] | 0% | 0% (n=1) | not reached | – (n=0) | – |
| mutual_exclusion | dup1_reorder | qwen3b | SH | 1 | 0% [0%, 79%] | 0% | 0% (n=1) | not reached | – (n=0) | – |
| mutual_exclusion | dup1_reorder | qwen7b | S0 | 1 | 0% [0%, 79%] | 0% | 0% (n=1) | not reached | – (n=0) | – |
| mutual_exclusion | dup1_reorder | qwen7b | S1 | 1 | 0% [0%, 79%] | 0% | 0% (n=1) | not reached | – (n=0) | – |
| mutual_exclusion | dup1_reorder | qwen7b | S2 | 1 | 0% [0%, 79%] | 0% | 0% (n=1) | not reached | – (n=0) | – |
| mutual_exclusion | dup1_reorder | qwen7b | S3 | 1 | 0% [0%, 79%] | 0% | 0% (n=1) | not reached | – (n=0) | – |
| mutual_exclusion | dup1_reorder | qwen7b | SH | 1 | 0% [0%, 79%] | 0% | 0% (n=1) | not reached | – (n=0) | – |
| reliable_delivery | dup1_reorder | qwen3b | S0 | 1 | 0% [0%, 79%] | 0% | 0% (n=1) | not reached | – (n=0) | – |
| reliable_delivery | dup1_reorder | qwen3b | S1 | 1 | 0% [0%, 79%] | 0% | 0% (n=1) | not reached | – (n=0) | – |
| reliable_delivery | dup1_reorder | qwen3b | S2 | 1 | 0% [0%, 79%] | 0% | 0% (n=1) | not reached | – (n=0) | – |
| reliable_delivery | dup1_reorder | qwen3b | S3 | 1 | 0% [0%, 79%] | 0% | 0% (n=1) | not reached | – (n=0) | – |
| reliable_delivery | dup1_reorder | qwen3b | SH | 1 | 0% [0%, 79%] | 0% | 0% (n=1) | not reached | – (n=0) | – |
| reliable_delivery | dup1_reorder | qwen7b | S0 | 1 | 100% [21%, 100%] | 100% | – (n=0) | 1 | 0% (n=1) | 2,757 |
| reliable_delivery | dup1_reorder | qwen7b | S1 | 1 | 100% [21%, 100%] | 100% | – (n=0) | 1 | 0% (n=1) | 2,743 |
| reliable_delivery | dup1_reorder | qwen7b | S2 | 1 | 100% [21%, 100%] | 0% | 100% (n=1) | 2 | 0% (n=1) | 5,911 |
| reliable_delivery | dup1_reorder | qwen7b | S3 | 1 | 100% [21%, 100%] | 100% | – (n=0) | 1 | 0% (n=1) | 2,761 |
| reliable_delivery | dup1_reorder | qwen7b | SH | 1 | 100% [21%, 100%] | 100% | – (n=0) | 1 | 0% (n=1) | 2,755 |

## Attempt outcome counts

| benchmark | fault | model | strategy | PASS | SAFETY_VIOLATION | DEADLOCK | VACUOUS | SCHEMA_ERROR | SYNTAX_ERROR | TIMEOUT |
|---|---|---|---|---|---|---|---|---|---|---|
| mutual_exclusion | dup1_reorder | qwen3b | S0 | 0 | 0 | 0 | 0 | 2 | 0 | 0 |
| mutual_exclusion | dup1_reorder | qwen3b | S1 | 0 | 0 | 0 | 0 | 2 | 0 | 0 |
| mutual_exclusion | dup1_reorder | qwen3b | S2 | 0 | 0 | 0 | 0 | 2 | 0 | 0 |
| mutual_exclusion | dup1_reorder | qwen3b | S3 | 0 | 0 | 1 | 0 | 1 | 0 | 0 |
| mutual_exclusion | dup1_reorder | qwen3b | SH | 0 | 0 | 0 | 0 | 2 | 0 | 0 |
| mutual_exclusion | dup1_reorder | qwen7b | S0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 |
| mutual_exclusion | dup1_reorder | qwen7b | S1 | 0 | 0 | 2 | 0 | 0 | 0 | 0 |
| mutual_exclusion | dup1_reorder | qwen7b | S2 | 0 | 0 | 1 | 0 | 1 | 0 | 0 |
| mutual_exclusion | dup1_reorder | qwen7b | S3 | 0 | 0 | 2 | 0 | 0 | 0 | 0 |
| mutual_exclusion | dup1_reorder | qwen7b | SH | 0 | 0 | 2 | 0 | 0 | 0 | 0 |
| reliable_delivery | dup1_reorder | qwen3b | S0 | 0 | 0 | 0 | 0 | 2 | 0 | 0 |
| reliable_delivery | dup1_reorder | qwen3b | S1 | 0 | 0 | 0 | 0 | 2 | 0 | 0 |
| reliable_delivery | dup1_reorder | qwen3b | S2 | 0 | 0 | 0 | 0 | 2 | 0 | 0 |
| reliable_delivery | dup1_reorder | qwen3b | S3 | 0 | 0 | 0 | 0 | 2 | 0 | 0 |
| reliable_delivery | dup1_reorder | qwen3b | SH | 0 | 0 | 0 | 0 | 2 | 0 | 0 |
| reliable_delivery | dup1_reorder | qwen7b | S0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| reliable_delivery | dup1_reorder | qwen7b | S1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| reliable_delivery | dup1_reorder | qwen7b | S2 | 1 | 0 | 0 | 0 | 1 | 0 | 0 |
| reliable_delivery | dup1_reorder | qwen7b | S3 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| reliable_delivery | dup1_reorder | qwen7b | SH | 1 | 0 | 0 | 0 | 0 | 0 | 0 |

## Pairwise comparisons (Fisher exact, Holm-adjusted; log-rank on attempts)

### mutual_exclusion / dup1_reorder / qwen3b
- S0 vs S1: Δ = +0 pp [-79, +79], Cohen's h = +0.00, p = 1, p_Holm = 1
- S0 vs S2: Δ = +0 pp [-79, +79], Cohen's h = +0.00, p = 1, p_Holm = 1
- S0 vs S3: Δ = +0 pp [-79, +79], Cohen's h = +0.00, p = 1, p_Holm = 1
- S0 vs SH: Δ = +0 pp [-79, +79], Cohen's h = +0.00, p = 1, p_Holm = 1
- S1 vs S2: Δ = +0 pp [-79, +79], Cohen's h = +0.00, p = 1, p_Holm = 1
- S1 vs S3: Δ = +0 pp [-79, +79], Cohen's h = +0.00, p = 1, p_Holm = 1
- S1 vs SH: Δ = +0 pp [-79, +79], Cohen's h = +0.00, p = 1, p_Holm = 1
- S2 vs S3: Δ = +0 pp [-79, +79], Cohen's h = +0.00, p = 1, p_Holm = 1
- S2 vs SH: Δ = +0 pp [-79, +79], Cohen's h = +0.00, p = 1, p_Holm = 1
- S3 vs SH: Δ = +0 pp [-79, +79], Cohen's h = +0.00, p = 1, p_Holm = 1
- log-rank S0 vs S1: χ² = 0.00, p = 1
- log-rank S0 vs S2: χ² = 0.00, p = 1
- log-rank S0 vs S3: χ² = 0.00, p = 1
- log-rank S0 vs SH: χ² = 0.00, p = 1
- log-rank S1 vs S2: χ² = 0.00, p = 1
- log-rank S1 vs S3: χ² = 0.00, p = 1
- log-rank S1 vs SH: χ² = 0.00, p = 1
- log-rank S2 vs S3: χ² = 0.00, p = 1
- log-rank S2 vs SH: χ² = 0.00, p = 1
- log-rank S3 vs SH: χ² = 0.00, p = 1

### mutual_exclusion / dup1_reorder / qwen7b
- S0 vs S1: Δ = +0 pp [-79, +79], Cohen's h = +0.00, p = 1, p_Holm = 1
- S0 vs S2: Δ = +0 pp [-79, +79], Cohen's h = +0.00, p = 1, p_Holm = 1
- S0 vs S3: Δ = +0 pp [-79, +79], Cohen's h = +0.00, p = 1, p_Holm = 1
- S0 vs SH: Δ = +0 pp [-79, +79], Cohen's h = +0.00, p = 1, p_Holm = 1
- S1 vs S2: Δ = +0 pp [-79, +79], Cohen's h = +0.00, p = 1, p_Holm = 1
- S1 vs S3: Δ = +0 pp [-79, +79], Cohen's h = +0.00, p = 1, p_Holm = 1
- S1 vs SH: Δ = +0 pp [-79, +79], Cohen's h = +0.00, p = 1, p_Holm = 1
- S2 vs S3: Δ = +0 pp [-79, +79], Cohen's h = +0.00, p = 1, p_Holm = 1
- S2 vs SH: Δ = +0 pp [-79, +79], Cohen's h = +0.00, p = 1, p_Holm = 1
- S3 vs SH: Δ = +0 pp [-79, +79], Cohen's h = +0.00, p = 1, p_Holm = 1
- log-rank S0 vs S1: χ² = 0.00, p = 1
- log-rank S0 vs S2: χ² = 0.00, p = 1
- log-rank S0 vs S3: χ² = 0.00, p = 1
- log-rank S0 vs SH: χ² = 0.00, p = 1
- log-rank S1 vs S2: χ² = 0.00, p = 1
- log-rank S1 vs S3: χ² = 0.00, p = 1
- log-rank S1 vs SH: χ² = 0.00, p = 1
- log-rank S2 vs S3: χ² = 0.00, p = 1
- log-rank S2 vs SH: χ² = 0.00, p = 1
- log-rank S3 vs SH: χ² = 0.00, p = 1

### reliable_delivery / dup1_reorder / qwen3b
- S0 vs S1: Δ = +0 pp [-79, +79], Cohen's h = +0.00, p = 1, p_Holm = 1
- S0 vs S2: Δ = +0 pp [-79, +79], Cohen's h = +0.00, p = 1, p_Holm = 1
- S0 vs S3: Δ = +0 pp [-79, +79], Cohen's h = +0.00, p = 1, p_Holm = 1
- S0 vs SH: Δ = +0 pp [-79, +79], Cohen's h = +0.00, p = 1, p_Holm = 1
- S1 vs S2: Δ = +0 pp [-79, +79], Cohen's h = +0.00, p = 1, p_Holm = 1
- S1 vs S3: Δ = +0 pp [-79, +79], Cohen's h = +0.00, p = 1, p_Holm = 1
- S1 vs SH: Δ = +0 pp [-79, +79], Cohen's h = +0.00, p = 1, p_Holm = 1
- S2 vs S3: Δ = +0 pp [-79, +79], Cohen's h = +0.00, p = 1, p_Holm = 1
- S2 vs SH: Δ = +0 pp [-79, +79], Cohen's h = +0.00, p = 1, p_Holm = 1
- S3 vs SH: Δ = +0 pp [-79, +79], Cohen's h = +0.00, p = 1, p_Holm = 1
- log-rank S0 vs S1: χ² = 0.00, p = 1
- log-rank S0 vs S2: χ² = 0.00, p = 1
- log-rank S0 vs S3: χ² = 0.00, p = 1
- log-rank S0 vs SH: χ² = 0.00, p = 1
- log-rank S1 vs S2: χ² = 0.00, p = 1
- log-rank S1 vs S3: χ² = 0.00, p = 1
- log-rank S1 vs SH: χ² = 0.00, p = 1
- log-rank S2 vs S3: χ² = 0.00, p = 1
- log-rank S2 vs SH: χ² = 0.00, p = 1
- log-rank S3 vs SH: χ² = 0.00, p = 1

### reliable_delivery / dup1_reorder / qwen7b
- S0 vs S1: Δ = +0 pp [-79, +79], Cohen's h = +0.00, p = 1, p_Holm = 1
- S0 vs S2: Δ = +0 pp [-79, +79], Cohen's h = +0.00, p = 1, p_Holm = 1
- S0 vs S3: Δ = +0 pp [-79, +79], Cohen's h = +0.00, p = 1, p_Holm = 1
- S0 vs SH: Δ = +0 pp [-79, +79], Cohen's h = +0.00, p = 1, p_Holm = 1
- S1 vs S2: Δ = +0 pp [-79, +79], Cohen's h = +0.00, p = 1, p_Holm = 1
- S1 vs S3: Δ = +0 pp [-79, +79], Cohen's h = +0.00, p = 1, p_Holm = 1
- S1 vs SH: Δ = +0 pp [-79, +79], Cohen's h = +0.00, p = 1, p_Holm = 1
- S2 vs S3: Δ = +0 pp [-79, +79], Cohen's h = +0.00, p = 1, p_Holm = 1
- S2 vs SH: Δ = +0 pp [-79, +79], Cohen's h = +0.00, p = 1, p_Holm = 1
- S3 vs SH: Δ = +0 pp [-79, +79], Cohen's h = +0.00, p = 1, p_Holm = 1
- log-rank S0 vs S1: χ² = 0.00, p = 1
- log-rank S0 vs S2: χ² = 1.00, p = 0.317
- log-rank S0 vs S3: χ² = 0.00, p = 1
- log-rank S0 vs SH: χ² = 0.00, p = 1
- log-rank S1 vs S2: χ² = 1.00, p = 0.317
- log-rank S1 vs S3: χ² = 0.00, p = 1
- log-rank S1 vs SH: χ² = 0.00, p = 1
- log-rank S2 vs S3: χ² = 1.00, p = 0.317
- log-rank S2 vs SH: χ² = 1.00, p = 0.317
- log-rank S3 vs SH: χ² = 0.00, p = 1

## Generalisation (exploratory tier)

| benchmark | fault | model | strategy | verified | robust success (all runs) | scale-only | fault-only | scale+fault | safety kept | progress kept |
|---|---|---|---|---|---|---|---|---|---|---|
| mutual_exclusion | dup1_reorder | qwen3b | S0 | 0/1 | 0% [0%, 79%] | – | – | – | – | – |
| mutual_exclusion | dup1_reorder | qwen3b | S1 | 0/1 | 0% [0%, 79%] | – | – | – | – | – |
| mutual_exclusion | dup1_reorder | qwen3b | S2 | 0/1 | 0% [0%, 79%] | – | – | – | – | – |
| mutual_exclusion | dup1_reorder | qwen3b | S3 | 0/1 | 0% [0%, 79%] | – | – | – | – | – |
| mutual_exclusion | dup1_reorder | qwen3b | SH | 0/1 | 0% [0%, 79%] | – | – | – | – | – |
| mutual_exclusion | dup1_reorder | qwen7b | S0 | 0/1 | 0% [0%, 79%] | – | – | – | – | – |
| mutual_exclusion | dup1_reorder | qwen7b | S1 | 0/1 | 0% [0%, 79%] | – | – | – | – | – |
| mutual_exclusion | dup1_reorder | qwen7b | S2 | 0/1 | 0% [0%, 79%] | – | – | – | – | – |
| mutual_exclusion | dup1_reorder | qwen7b | S3 | 0/1 | 0% [0%, 79%] | – | – | – | – | – |
| mutual_exclusion | dup1_reorder | qwen7b | SH | 0/1 | 0% [0%, 79%] | – | – | – | – | – |
| reliable_delivery | dup1_reorder | qwen3b | S0 | 0/1 | 0% [0%, 79%] | – | – | – | – | – |
| reliable_delivery | dup1_reorder | qwen3b | S1 | 0/1 | 0% [0%, 79%] | – | – | – | – | – |
| reliable_delivery | dup1_reorder | qwen3b | S2 | 0/1 | 0% [0%, 79%] | – | – | – | – | – |
| reliable_delivery | dup1_reorder | qwen3b | S3 | 0/1 | 0% [0%, 79%] | – | – | – | – | – |
| reliable_delivery | dup1_reorder | qwen3b | SH | 0/1 | 0% [0%, 79%] | – | – | – | – | – |
| reliable_delivery | dup1_reorder | qwen7b | S0 | 1/1 | 0% [0%, 79%] | 100% | 0% | 0% | 100% | 0% |
| reliable_delivery | dup1_reorder | qwen7b | S1 | 1/1 | 0% [0%, 79%] | 100% | 0% | 0% | 0% | 100% |
| reliable_delivery | dup1_reorder | qwen7b | S2 | 1/1 | 0% [0%, 79%] | 100% | 0% | 0% | 100% | 0% |
| reliable_delivery | dup1_reorder | qwen7b | S3 | 1/1 | 0% [0%, 79%] | 100% | 0% | 0% | 0% | 100% |
| reliable_delivery | dup1_reorder | qwen7b | SH | 1/1 | 0% [0%, 79%] | 100% | 0% | 0% | 0% | 100% |

Held-out rates are among verified runs (n = verified). Robust success = verified AND every exploratory held-out configuration passed, over all runs.

Proportions use Wilson score intervals; differences use Newcombe's method. Runs that ended in infrastructure failures are excluded and listed in runs.jsonl. Verification is finite-instance model checking, not a proof for all parameters.

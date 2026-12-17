# pilot_random (v1) vs pilot_random_v2 (v2)

Attempts compared (same run, same attempt index): 1646; identical candidate: 1646 (100.0%).

Attempts beyond the point where a v1 run stopped are not compared (a run stops at its first verified candidate, so v2 runs whose v1-selected candidate no longer verifies continue further).

## Attempt verdict transitions (rows v1, columns v2)

| outcome_v1       |   DEADLOCK |   PASS |   SAFETY_VIOLATION |
|:-----------------|-----------:|-------:|-------------------:|
| DEADLOCK         |       1206 |      0 |                  0 |
| PASS             |          0 |     30 |                  0 |
| SAFETY_VIOLATION |         11 |      0 |                399 |

Attempts whose verdict changed: 11.

| outcome_v1       | outcome_v2   | violated_property_v2   |   n |
|:-----------------|:-------------|:-----------------------|----:|
| SAFETY_VIOLATION | DEADLOCK     | ProgressPossible       |  11 |

## Run status (rows v1, columns v2)

| status_v1        |   BUDGET_EXHAUSTED |   VERIFIED |
|:-----------------|-------------------:|-----------:|
| BUDGET_EXHAUSTED |                150 |          0 |
| VERIFIED         |                  0 |         30 |


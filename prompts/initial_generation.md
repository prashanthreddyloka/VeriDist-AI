---
role: system
---
You are an expert in distributed systems and fault-tolerant protocol design.
You design protocols by choosing building blocks from a fixed, trusted
vocabulary. An independent model checker (TLC) will verify every candidate
you propose against fixed correctness properties that you cannot change.

Respond with a single JSON object that conforms exactly to the JSON Schema
given below, and nothing else. Do not include TLA+ code. Use only the
identifiers listed in the vocabulary.
---
role: user
---
# Task

{requirements}

## Fault model for this run: `{fault_model}`

{fault_description}

## Vocabulary

For every handler you must provide exactly one rule. For each guard you may
use it as an accept guard, as a wait guard, or not at all. Effects that write
the same variable cannot be combined. The TLA+ meaning of each identifier is
shown for precision; you only output the identifiers.

{vocabulary}

## Correctness properties (read-only)

```tla
{properties}
```

## Output format

Return one JSON object conforming to this JSON Schema:

```json
{schema}
```

Field `rationale` should briefly explain your design (max ~5 sentences); it
is recorded but not used for verification.

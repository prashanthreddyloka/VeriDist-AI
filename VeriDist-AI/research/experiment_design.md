# Experiment design (technical, version 2)

The research questions, hypotheses and pre-specified comparisons are in
`research_protocol.md`. This document describes how they are implemented.

## 1. Experiments

| Name | Status | Purpose | Arms / models | Training fault models | Runs |
|---|---|---|---|---|---|
| `pilot_random` | v1, frozen, exploratory | first chance baseline | random, S0 | normal, duplication, dup_reorder | 180 |
| `pilot_random_v2` | v2, exploratory | same candidates as v1 (`seed_namespace`), v2 verification + tiered held-out | random, S0 | same | 180 |
| `baselines_v2` | v2 | chance and non-LLM counterexample search for the main design | random, cex_local_search | dup1_reorder | 120 |
| `baselines_cex_v2` | v2 | non-LLM counterexample search under the pilot fault models | cex_local_search | normal, duplication, dup_reorder | 180 |
| enumeration | v2 | exact pass fraction and behavioural classes | all candidates (RD); uniform sample of 2,000 (ME) | dup1_reorder | 10,368 + 2,000 candidates |
| `pilot_llm_v2` | v2, not yet run | provider check, sizing | claude × S0, SH, S1, S2, S3 | dup1_reorder | 15 |
| `main_v2` | v2, not yet run | primary study | gpt, claude × S0, SH, S1, S2, S3 | dup1_reorder | 200 |

`dup1_reorder` (one duplication, reordering) is the main training fault
model. It is harsh enough that many defects are visible during training, and
it leaves loss, crash-recovery and larger duplication budgets unseen.

## 2. Verification levels (profile v2)

Per configuration, in this order (`src/veridist/verification/tlc_runner.py`):

1. **Safety + progress** (one TLC run): safety invariants plus
   `ProgressPossible` (ME, RD). A violated progress invariant is reported as
   DEADLOCK.
2. **Existential witness** (non-vacuity), if 1 passed.
3. **Liveness** under `FairSpec`, if 2 passed.

`ConfigVerification.checks` records which levels were checked and their
results, so safety and progress outcomes are always reported separately. See
`formal_audit.md` for assumptions, lemmas and the progress hierarchy.

## 3. Configurations

Training and held-out configurations are in `configs/benchmarks.yaml`.

| | training | exploratory held-out | confirmatory held-out |
|---|---|---|---|
| ME | N=2, MaxReq=2 | scale: N=3; faults: dup1, reorder, loss1, dup1_reorder; scale+fault: N=3 & reorder_loss1 | scale: MaxReq=3; faults: duplication (2), dup_reorder (2), dup1_reorder_loss1; scale+fault: MaxReq=3 & dup_reorder |
| RD | K=2, Retries=2, Cap=2 | scale: K=3; faults: dup1, reorder, loss1, crash1; scale+fault: K=3 & crash1 | scale: Retries=3, Cap=3; faults: dup1_crash1, reorder_crash1, all1; scale+fault: Retries=3, Cap=3 & all1 |
| Consensus | NAcc=3, MaxBallot=2 | scale: MaxBallot=3 | scale: NAcc=4 |

Held-out configurations equal to the training configuration are dropped
automatically. A different training fault model can therefore yield a
different exploratory set; the per-run records list exactly which
configurations were evaluated (`held_out[*].config`, `kind`, `tier`).

**Comparability of criteria.** v2 uses the same verification levels in every
configuration. The single remaining asymmetry is the ME loss excuse: after an
actual message loss, being stuck is not a failure, because ME has no
retransmission. RD has no excuse (losses ≤ Retries). Consensus has no
progress invariant (termination is not required) but does have liveness.

## 4. Single and combined faults

`configs/fault_models.yaml` defines single faults with budget 1 (`dup1`,
`reorder`, `loss1`, `crash1`) and combinations with budget 1 per fault type.
The v1 models are kept unchanged for provenance; their budgets differ
(`duplication` = 2), so they confound fault type with budget, and v2
analyses that attribute failures to a fault *type* use only the budget-1
models.

## 5. Baselines

* **random**: uniform over the candidate space (rejection sampling per
  handler; equivalent to `CandidateSpace.sample`).
* **cex_local_search**: starts from a uniform random candidate. After each
  failure it changes one decision (a guard's placement, or adding or removing
  one effect) in a handler whose action appears in the counterexample trace,
  never revisiting a candidate, with a random restart when no unvisited
  neighbour exists. It uses the structured report, never prompts.
* **enumeration**: `scripts/enumerate_space.py`. For each candidate it
  computes the full set of violated properties (one TLC pass with a monitor
  module), a behavioural fingerprint (labelled state graph), and the
  witness/liveness verdicts. From this it derives the exact pass fraction p
  and the exact probability 1 − (1 − p)^10 that uniform random search
  succeeds within 10 draws.

**Syntactic vs semantic distinctness.** The candidate-space sizes (10,368;
34,992; 104,976) count syntactically distinct candidates. The enumeration
reports the number of distinct behaviours (state-graph fingerprints) on the
training instance. This is an upper bound on observable distinctness: it also
distinguishes protocols that differ only in state they never read.

## 6. Feedback content (exact templates, hashed into every manifest)

* `prompts/initial_generation.md`: requirements, fault description,
  vocabulary with TLA+ meaning, property definitions (read-only), JSON Schema.
* `prompts/history_only.md` (SH): "not accepted, propose a different candidate".
* `prompts/generic_feedback.md` (S1): category + description.
* `prompts/raw_counterexample.md` (S2): category, configuration, violated
  property name + definition, raw TLC trace.
* `prompts/structured_counterexample.md` (S3): the same, with the normalized
  trace instead of the raw TLC text.
* `prompts/schema_error.md` (SH, S1–S3 identically).

## 7. Provider-specific structured output

| Provider | Mode | Notes |
|---|---|---|
| OpenAI | `response_format: json_schema` (`strict: false`) | the schema uses `const`/`anyOf`; strict mode may require schema changes, to be verified by `veridist smoke` |
| Anthropic | forced tool call (`tool_choice`) with the schema as `input_schema` | not identical to OpenAI's mechanism; recorded per attempt (`provider_metadata.structured_output`) |
| OpenAI-compatible (Qwen) | prompt-only by default | schema-validity differences expected; reported |

Because the mechanisms differ, schema-validity rates and their effect on
success must be reported per provider and never pooled across providers.

## 8. Data captured per attempt (additions in v2)

Prompt characters and number of messages, feedback characters, finish
reason, truncation flag, provenance (fingerprint id, git commit, dirty flag),
a reference to the compiled specification, and references to the raw TLC
output of every model-checking run (`tlc/*.txt.gz`).

## 9. Analysis

`veridist analyze <exp>` produces the condition summary (incl. robust
success, held-out by kind, safety vs progress), the H3 table
(`h3_scale_vs_fault.csv`, exact McNemar), the Fisher/Holm and log-rank tests,
infrastructure-failure bounds (`infra_failures.csv`) and figures.
`scripts/compare_v1_v2.py` compares the two random pilots candidate by
candidate. `veridist confirm <exp>` runs the confirmatory tier once.

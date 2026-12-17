# Research protocol (version 2)

*Pre-registration-style document. Version 2 was drafted on 2026-12-13 in
response to the Phase 2 audit, **before any LLM experiment was run**. It
replaces version 1 (git history, commit c636b6a). Every later change goes in
the change log (§10) with date and reason. **The human researcher must
review and approve this version before `main_v2` is run** (§11).*

## 1. Title and research question

**Beyond Bounded Correctness: Evaluating Counterexample-Guided LLM Protocol
Synthesis under Unseen Distributed Fault Models**

**RQ.** Does counterexample-guided LLM protocol synthesis produce protocols
that generalise to unseen distributed fault models more effectively than
independent generation and non-LLM search, or does it primarily optimise
correctness within the verification environments observed during refinement?

The v1 question (does feedback improve verified success at all?) remains as
secondary hypothesis H1. The exploratory pilot motivates the refocus: for
random search, protocols correct at the training configuration almost never
failed at larger scales, but frequently failed under unseen fault models
(`results/processed/pilot_random/`, exploratory).

## 2. Hypotheses

| ID | Hypothesis | Status |
|---|---|---|
| H1 | Counterexample feedback (S2, S3) increases the proportion of runs that find a protocol passing all training checks, compared with no feedback (S0) and with history alone (SH). | secondary |
| H2 | Given identical property information, a structured counterexample (S3) needs fewer attempts than a raw TLC trace (S2). | secondary |
| **H3** | **Among runs that find a training-verified protocol, the protocol fails unseen fault models more often than it fails larger scales; and counterexample-guided arms do not reduce this gap relative to S0/SH.** | **primary** |
| H4 | Constraining the search space improves verification success and reduces cost. | deferred (needs a free-form arm; not run in v2) |

H3 is phrased so that both outcomes are informative: if feedback arms
generalise *better* across fault models, that refutes the second clause.

## 3. Arms and controls

| Arm | Information after a failure | Contrast it isolates |
|---|---|---|
| S0 | none (fresh sample) | baseline |
| SH | own previous candidates, "not accepted" | **S0 vs SH**: effect of history |
| S1 | SH + failure category | **SH vs S1**: effect of knowing *that/how* it failed |
| S2 | S1 + violated property (name + TLA+ definition) + raw TLC trace | **S1 vs S2**: effect of a counterexample |
| S3 | S1 + the *same* property information + structured trace | **S2 vs S3**: representation only |
| random | uniform over the candidate space | chance |
| cex_local_search | one-decision change in handlers implicated by the counterexample, tabu, random restarts | non-LLM use of counterexamples |
| enumeration (RD exhaustive) | — | exact pass fraction; exact chance-success probability |

All arms use the same budget (10 candidates), training configuration,
verification profile (v2), timeout and exploratory held-out tier. S2 and S3
can optionally be run with an equal character budget for the counterexample
part (`feedback_char_budget`); prompt sizes are recorded per attempt.

## 4. Pre-specified comparisons (main_v2)

Unit: run. Per (benchmark, model).

**Primary (H3).** Among VERIFIED runs, the paired difference within each
run between *scale-only* held-out pass and *fault-only* held-out pass
(exploratory tier), pooled per arm. Test: exact McNemar on discordant pairs,
per arm; Holm across arms. Reported with the proportions and Wilson CIs. The
**end-to-end robust success rate** (verified AND all exploratory held-out
configurations pass, over ALL runs) is reported alongside, per arm, with
Wilson CIs. Arms are compared on robust success with Fisher's exact test
(S3 vs S0, S3 vs SH, S2 vs S0, S2 vs SH), with Holm correction across these
four tests.

**Secondary.**
- H1: verified success, S2 vs S0, S3 vs S0, S2 vs SH, S3 vs SH (Fisher, Holm, Newcombe CI, Cohen's h).
- H2: attempts to verification, S3 vs S2 (log-rank; Kaplan–Meier, censored at 10).
- History effect: S0 vs SH. Category effect: SH vs S1.
- Safety vs progress generalisation, reported separately.
- LLM arms vs non-LLM baselines on verified and robust success (descriptive, with CIs).

**Confirmatory evaluation.** After all main_v2 runs finish and this plan is
frozen: `veridist confirm main_v2` evaluates the selected candidates once on
the confirmatory tier. The primary H3 analysis is then repeated on the
confirmatory tier and reported as the confirmatory result. Exploratory-tier
results are labelled exploratory.

Everything else is exploratory and labelled as such.

## 5. Sample size and stopping

Plan: 10 runs per arm per (benchmark, model), i.e. 200 runs for 2 models ×
2 benchmarks × 5 arms. The primary H3 comparison is within-run (paired) and
depends on the number of verified runs. The baselines indicate that this
number may be small for some conditions; this will be reported, not
compensated. **Sizing rule (fixed now):** after `pilot_llm_v2` (3 reps per
arm), if fewer than 3 of 15 runs per benchmark are verified for the pilot
model, the main experiment is not run for that benchmark in its current form;
the result is reported as a finding. No other data-dependent changes to N.

## 6. Outcome definitions

- **Verified**: passes the training configuration on every v2 level (safety,
  progress, existential witness, liveness).
- **Held-out pass** (per configuration): the same levels hold. A held-out
  failure is classified as a *safety* failure (SAFETY_VIOLATION) or a
  *progress* failure (DEADLOCK, VACUOUS, LIVENESS_VIOLATION); TIMEOUT/TOOL_ERROR
  is *inconclusive* and counted as not passing, and reported.
- **Kinds**: scale_only, fault_only, scale_and_fault (`configs/benchmarks.yaml`).
- **Robust success** (unconditional): verified AND all exploratory held-out
  configurations pass, over all runs.

## 7. Errors and exclusions

| Category | Meaning | Counted as |
|---|---|---|
| INFRA_FAILURE (run) | provider unreachable after retries, verifier crash | excluded from rates; reported per condition with a worst-case bound that counts them as failures (`infra_failures.csv`) |
| SCHEMA_ERROR (attempt) | response not a valid candidate | model failure (consumes budget) |
| RESPONSE_TRUNCATED (attempt) | output cut off at the token limit | model failure (consumes budget), reported separately |
| TIMEOUT (attempt) | TLC exceeded the limit | not verified; reported |

If infra failures in any condition exceed 10% of its runs, the affected runs
are re-run before analysis; if that is impossible, both bounds are reported
and no confirmatory claim is made for that condition.

## 8. Provider validation (before any paid run)

1. `veridist smoke <model>` for each model: record the identifier reported,
   finish reason, token usage, structured-output mode and schema validity.
2. Configure `omit_temperature` or other per-model options only on the basis
   of smoke-test evidence; record them in `configs/models.yaml`.
3. Run `pilot_llm_v2`. Check truncation rates and token costs. Fill in
   pricing. Decide on main_v2 per §5.

## 9. Data provenance

Every experiment directory has an immutable manifest with a configuration
fingerprint; incompatible resumes are refused; the git commit and dirty state
are recorded per invocation and per run; raw TLC output and compiled
specifications are stored. v1 data (`pilot_random`) are preserved unchanged
and are labelled exploratory.

## 10. Change log

| Date | Change | Reason |
|---|---|---|
| 2026-12-09 | v1 | — |
| 2026-12-13 | v2: refocused RQ (H3 primary); SH arm; content-equivalent S2/S3; progress hierarchy and liveness; tiered held-out; non-LLM baselines; provenance rules | Phase 2 audit (see AUDIT_RESPONSE.md) |

## 11. Approval

- [ ] Reviewed and approved by the human researcher (name, date): ____________
- [ ] Supervisor/advisor feedback incorporated (if any): ____________

# VeriDist AI

**Beyond Bounded Correctness: Evaluating Counterexample-Guided LLM Protocol
Synthesis under Unseen Distributed Fault Models**

VeriDist AI is an exploratory research framework for one question (research
protocol v2, `research/research_protocol.md`):

> Does counterexample-guided LLM protocol synthesis produce protocols that
> generalise to unseen distributed fault models more effectively than
> independent generation and non-LLM search, or does it primarily optimise
> correctness within the verification environments it was refined against?

> **Audit status.** The project went through an AI-assisted Phase 2 audit; independent researcher review remains outstanding.
> Every finding, the change made and its evidence are listed in
> [`AUDIT_RESPONSE.md`](AUDIT_RESPONSE.md). Verification version 2 is current;
> version 1 data are preserved unchanged and labelled exploratory.

A model proposes a protocol. The protocol is built only from a trusted vocabulary
of guards and effects, so the model never writes TLA+. The proposal is compiled
deterministically into a TLA+ specification and checked exhaustively by the TLC
model checker on a finite instance, at four separately reported levels: safety,
progress (deadlock freedom), existential non-vacuity, and liveness under an
explicitly stated fairness assumption. If it fails, one of five controlled
feedback arms decides what the model sees next (S0, SH, S1, S2, S3), within a
fixed budget. Protocols that pass are re-checked on **held-out** configurations
(larger scale, unseen fault model, or both), split into an exploratory and a
confirmatory tier, never fed back.

**The model never controls the verification criteria.** It cannot change
properties, fault models, configurations, initial states or how results are
judged. These artefacts are hash-locked and checked before every TLC run.

---

## Status (what exists, and what does not yet)

| Component | Status |
|---|---|
| 3 benchmarks (mutual exclusion, reliable delivery with crash-recovery, consensus), trusted TLA+ templates, properties, vocabularies — **version 2** | ✅ |
| 4 verification levels: safety, progress (`ProgressPossible`), existential witness, liveness under stated fairness | ✅ |
| Reference + 21 defective protocols; archived v2 validation recorded **93/93 expected outcomes** | ✅ |
| Hand-written `baseline.tla` / `faulty.tla` cross-checking the compiler | ✅ identical state counts |
| Feedback arms S0, SH, S1, S2, S3 (S2/S3 content-equivalent) | ✅ implemented, tested with scripted models |
| Immutable experiment provenance (fingerprints, refused incompatible resumes, git state, raw TLC output) | ✅ |
| Tiered held-out evaluation (exploratory / confirmatory × scale / fault / both) | ✅ |
| Non-LLM baselines: random, counterexample-guided local search, exhaustive enumeration (RD), sampled enumeration (ME) | ✅ run, see results |
| `pilot_random` (v1, 180 runs) | ✅ preserved, exploratory |
| `pilot_random_v2` (same 1,646 candidates, v2 verification) | ✅ exploratory |
| Local Qwen2.5-Coder pilot, 20 runs / 36 attempts | Recorded exploratory results; see below |
| Local Qwen follow-up | Interrupted: 7 of 15 planned runs completed, none verified |
| Main LLM study and confirmatory tier | Not run |

### Local LLM pilot (exploratory)

The archived pilot contains 20 runs (36 attempts) using Qwen2.5-Coder 3B and 7B.
Five runs produced reliable-delivery candidates verified in their refinement
configuration, representing **three distinct candidate fingerprints**. All
five failed at least one held-out check. The five selected runs passed
larger-scale, duplication-only, reordering-only and loss-only checks (20/20
configuration checks), but failed every crash-recovery check (0/10: six safety
violations and four progress failures). Four of the five passes occurred on the
first attempt, and one followed a schema error. The pilot therefore does **not**
establish a causal benefit of formal counterexample feedback.

See [recorded runs](results/raw/pilot_ollama_v2/runs.jsonl) and
[analysis](results/processed/pilot_ollama_v2/report.md). The interrupted
follow-up is preserved separately, not counted as a completed experiment.
These are archived observations, not a fresh LLM execution.

**Review release:** This snapshot is prepared for owner review, not publication.
See [release review notes](RELEASE_REVIEW.md) for the audit scope, provenance,
privacy transformations and unresolved validation items. Derived PDF, PNG,
SQLite and Parquet files were excluded from this review copy; raw text data and
CSV/JSON analyses are retained and figures/databases can be regenerated.

### Exploratory result so far (random baseline, no LLM)

`pilot_random_v2` re-ran exactly the 1,646 random candidates of the v1 pilot
under verification v2. All 30 candidates that passed training passed **every
larger-scale** held-out check, but only **1 of 30** passed every **unseen
single-fault** check. Within runs, every discordant pair favoured scale
(e.g. reliable delivery under `normal`: 12 vs 0, exact McNemar p = 0.0005).
Many held-out failures are progress failures rather than safety violations.
This asymmetry motivates the revised research question. It is a chance
baseline, not evidence about LLMs. Details:
[`results/processed/pilot_random_v2/report.md`](results/processed/pilot_random_v2/report.md).

Non-LLM ground truth and baselines (training fault model `dup1_reorder`):

| | Reliable delivery | Mutual exclusion |
|---|---|---|
| Candidates evaluated with TLC | **all 10,368** | uniform sample of 2,000 / 34,992 |
| Passing candidates | 414 (3.99%) | 0 (upper 95% bound ≈ 0.19%) |
| Distinct behaviours (all / passing) | 530 / 42 | 327 / 0 |
| Exact chance of success in 10 random draws | 33.5% | below ≈ 2% |
| Random search, runs verified | 9/30 (30%) | 0/30 |
| Counterexample-guided local search, runs verified | 5/30 (17%) | 0/30 |

Across the whole reliable-delivery space, `NoUnauthorizedDelivery` is never
violated (it holds by construction), and no candidate that passes progress
fails the witness or liveness. See [`AUDIT_RESPONSE.md`](AUDIT_RESPONSE.md) §4.

---

## Architecture

```mermaid
flowchart LR
    subgraph Untrusted
      M[LLM / random baseline]
    end
    subgraph Trusted["Trusted (hash-locked; independent review pending)"]
      V[vocabulary.yaml]
      T[template.tla]
      P[invariants.tla]
      C[configs/*.yaml]
    end
    M -- "JSON: identifiers only" --> S[Pydantic + semantic validation]
    S -- schema error --> F
    S --> X[Deterministic compiler]
    V --> X
    T --> X
    X --> I[Integrity check: template + manifest]
    I --> TLC[TLC: safety + deadlock, then non-vacuity]
    P --> TLC
    C --> TLC
    TLC -- PASS --> H[Held-out TLC configs\nnever fed back]
    TLC -- counterexample --> F[Feedback strategy S0/S1/S2/S3]
    F --> M
    TLC --> L[(raw logs, counterexamples,\nprompts, candidates)]
    H --> L
    L --> A[Metrics, statistics, figures, report]
```

| Arm | What the model sees after a failure |
|---|---|
| **S0** Independent sampling | Nothing: a fresh sample from the same initial prompt |
| **SH** History only (control) | Its previous candidates + "not accepted, propose a different one" |
| **S1** Generic feedback | SH + the failure category |
| **S2** Raw counterexample | S1 + violated property (name and TLA+ definition) + the unmodified TLC trace |
| **S3** Structured counterexample | S1 + the **same** property information + normalized step list (action, parameters, handled message, changed variables) |

Verification outcomes are always distinguished: `PASS`, `SAFETY_VIOLATION`,
`DEADLOCK` (progress), `VACUOUS` (safe only because nothing ever happens),
`LIVENESS_VIOLATION`, `SCHEMA_ERROR`, `RESPONSE_TRUNCATED`, `SYNTAX_ERROR`,
`TIMEOUT`, `TOOL_ERROR`. **A timeout is never recorded as verified.** All
verdicts are for finite instances (`research/formal_audit.md`).

---

## Benchmarks

| Benchmark | Handlers synthesised | Candidate space | Properties | Fault models |
|---|---|---|---|---|
| `mutual_exclusion` | coordinator `on_request`, `on_release`; client `on_grant` | 34,992 | TypeOK, MutualExclusion, RequestIntegrity, ReleaseIntegrity; progress (excused only after an actual loss); non-vacuity; liveness `EveryRequestServed` | all except crash |
| `reliable_delivery` | receiver `on_data`; sender `on_ack` | 10,368 | TypeOK, NoDuplicateEffects, AckIntegrity, NoUnauthorizedDelivery (holds by construction; regression guard); progress; non-vacuity; liveness `EventuallyAllAcknowledged` | all, incl. receiver crash-recovery |
| `consensus` (optional) | acceptor `on_prepare`, `on_accept`; proposer `on_promises` | 104,976 | TypeOK, Agreement, Validity, Integrity; non-vacuity; liveness `EventuallyChosen` (no termination requirement) | message-set network (delay/dup/reorder/loss) |

Candidate-space sizes count **syntactically** distinct candidates; the
enumeration reports how many distinct *behaviours* they produce.

Each benchmark directory contains `requirements.md` (the prose task given to
models), `template.tla`, `invariants.tla`, `vocabulary.yaml`, `benchmark.yaml`,
`MC.cfg`, `reference/`, `defective/` + `expected_outcomes.yaml`, and the
hand-written `baseline.tla` / `faulty.tla`.

Some findings from building the benchmarks (from TLC runs, not LLM experiments):

* The stale-release bug in mutual exclusion only appears under duplication
  **and** reordering. With FIFO channels the duplicate release is always
  handled before the new request.
* In reliable delivery, a receiver with *volatile* deduplication, and one that
  relies on sequence numbers, pass every network-fault model (duplication,
  reordering, loss, all combined) and fail only once the receiver can crash.
  This is the exactly-once problem that checkpointing in stream processors
  solves.
* Missing deduplication and unguarded ack handling fail even with no network
  faults, because the sender's own retransmissions create duplicates.

---

## Quick start

```bash
# 1. Python 3.11+, Java 11+ (17/21 recommended)
make install          # pip install -e ".[analysis,dashboard,dev]"
make tools            # downloads tla2tools.jar v1.8.0 into tools/

# 2. Check that the verifier separates good from bad protocols (≈8 min)
veridist validate

# 3. Look at a counterexample
veridist verify benchmarks/mutual_exclusion/defective/stale_release_by_process.json \
    -f dup_reorder --trace

# 4. Run the full test suite
make test             # fast tests
make test-all         # + real TLC tests (≈10 min)
```

Or with Docker: `docker compose run --rm veridist make validate`.

### Useful commands

```bash
veridist benchmarks                       # list benchmarks + search-space sizes
veridist schema mutual_exclusion          # JSON Schema models must follow
veridist prompt mutual_exclusion -f dup_reorder   # exact initial prompt
veridist compile candidate.json -b mutual_exclusion
veridist verify candidate.json -b reliable_delivery -f crash_dup --held-out --all
veridist simulate candidate.json -b reliable_delivery -f crash_dup --runs 500
veridist manifest                         # check trusted-file hashes
veridist smoke claude --verify            # one real API request; records what the provider returns
veridist confirm main_v2                  # confirmatory tier, once, after analysis plan is frozen
python scripts/enumerate_space.py reliable_delivery dup1_reorder   # exhaustive ground truth
python scripts/compare_v1_v2.py           # v1 vs v2 verdicts on identical candidates
```

---

## Running experiments

Experiments are defined in [`configs/experiments.yaml`](configs/experiments.yaml),
models in [`configs/models.yaml`](configs/models.yaml).

```bash
cp .env.example .env     # add API keys and exact model identifiers
set -a; source .env; set +a

veridist smoke gpt && veridist smoke claude   # check each provider first
veridist run pilot_llm_v2      # small LLM pilot: sizing decision per research_protocol.md §5
veridist run main_v2           # 2 benchmarks × 5 arms × 2 models × 10 reps
veridist analyze main_v2       # → results/processed/main_v2/report.md + figures
veridist confirm main_v2       # confirmatory tier, once
```

Runs are **resumable**, but only under an identical configuration
fingerprint: changing anything that affects results (benchmarks, fault models,
verification scales, prompts, models, verification profile) requires a new
experiment name. Experiments refuse to start from a dirty working tree.
Infrastructure failures are logged, retried and reported with worst-case
bounds; they never count as model failures.

Outputs:

```
results/raw/<exp>/            runs.jsonl, attempts.jsonl, prompts/, manifest.json
results/counterexamples/      every counterexample (structured + raw)
results/generated_protocols/  every valid candidate, TLA+ of selected ones
results/processed/<exp>/      runs/summary (csv, parquet, sqlite), statistics.json, report.md
results/figures/<exp>/        PNG + PDF figures
```

Dashboard: `streamlit run dashboard/app.py`.

---

## Repository layout

```
benchmarks/           trusted benchmark definitions (+ MANIFEST.json hashes)
configs/              models, experiments, fault models, verification scales
prompts/              versioned prompt templates (hashed into every run)
src/veridist/
  generation/         candidate schema, model clients, prompt builder, generator
  verification/       compiler, TLC runner, trace parser, integrity checks
  refinement/         feedback strategies S0–S3, trace formatter, search loop
  simulation/         SimPy network, nodes, fault injector, scheduler
  experiments/        runner, metrics, statistics, analysis/figures
  cli.py
tests/                pytest suite (fast + real-TLC tests)
notebooks/            experimental and failure analysis
dashboard/            Streamlit research console
research/             literature review, protocol, design, diary, limitations, report
```

---

## Scientific integrity

* The model's output is restricted to vocabulary identifiers. All TLA+, all
  properties and all configurations are fixed independently of candidate generation and hash-locked
  (`benchmarks/MANIFEST.json`). Integrity tests in `tests/test_invariant_integrity.py`.
* TLC determines the bounded verification verdicts. No LLM judges correctness.
* Passing means **no violation in a finite instance** (e.g. 2 clients, 2
  requests each). It is not a proof for all instances. See
  [`research/formal_audit.md`](research/formal_audit.md) and
  [`research/limitations.md`](research/limitations.md).
* Failed, timed-out and infrastructure-failed runs are kept in the raw logs.
* Held-out results are never fed back to the model.
* The project is maintained by Prashanth Reddy Loka. AI coding assistance
  was used to build this framework; independent personal review is pending. See
  [`research/contribution_statement.md`](research/contribution_statement.md).

## Citing

See [`CITATION.cff`](CITATION.cff). Related work this project builds on is
reviewed in [`research/literature_review.md`](research/literature_review.md).
This project does **not** claim novelty for counterexample-guided protocol
synthesis, for LLMs combined with TLC, or for LLM repair from TLA+
counterexamples; closely related work includes Scythe, PolySemist,
"Can LLMs Perform Synthesis?" (FMCAD 2026) and TraceFix (CAIS 2026). The
contribution under evaluation is a controlled study of generalisation to
unseen fault models, with feedback arms that separate history, category,
counterexample and representation, and with non-LLM baselines.

## License

MIT — see [`LICENSE`](LICENSE). TLA+ tools are distributed under their own
MIT license and are downloaded, not vendored.

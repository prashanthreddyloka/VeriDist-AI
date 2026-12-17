# Research diary

**Project owner:** Prashanth Reddy Loka

*Dated records of implementation, experiments and methodological changes.
The four historical milestone entries below were drafted by the coding
assistant during AI-assisted development; they record project activity and
are not evidence of independent work or personal reasoning by the project
owner. See `contribution_statement.md` for attribution. Personal reflections
and independent review decisions should be recorded separately using the
final template.*

---

### 2026-12-09 — Framework and benchmark implementation

**Done.** The project implementation includes the full pipeline (schema → compiler → TLC → feedback
→ held-out evaluation → statistics) and three benchmarks. The initial
implementation was produced with an AI coding assistant (Claude) from the
project research specification; see `contribution_statement.md`. Everything below
was produced by actually running TLC.

**Design decisions and why.**

* *Handlers with accept / wait guards.* The assistant's first design had one
  guard list, which cannot express "discard stale messages but defer fresh
  ones while the lock is busy". With FIFO channels this distinction decides
  between correctness and head-of-line deadlock (`defer_stale_messages`), so
  guards were split into accept and wait guards.
* *Deadlock vs. vacuity.* A protocol that never grants trivially satisfies
  every safety property. A non-vacuity witness (an invariant that must be
  *violated*) and a "terminated" stuttering step were added, so that deadlock
  means "stuck before finishing".
* *Duplication as an action parameter.* TLC could not name handler steps in
  counterexamples: the steps were labelled "Next" with no parameters, because
  the quantifier ranged over a state-dependent set (`DOMAIN channel`) and
  delivery contained a disjunction. The duplication choice was made an
  explicit boolean parameter, and the index quantified over a constant range
  (bounded, and checked by `TypeOK`). Traces now read
  `CoordOnRelease(p=1, i=1, dup=TRUE) handling m = rel(1,1)`, which is what
  S3 shows the model.
* *Per-message retry budget (RD).* With a global retransmission budget, the
  correct protocol deadlocked because the environment could spend the whole
  budget on message 1; a per-message budget was adopted instead.

**Observations (TLC, not LLM).**

* 84/84 expected outcomes confirmed across 3 benchmarks.
* Hand-written `baseline.tla` and compiled reference agree on distinct-state
  counts in every configuration tried (e.g. ME dup_reorder N=3: 32,828; RD
  crash_dup K=3: 7,020). This is an independent check of the compiler.
* The stale-release bug needs duplication **and** reordering. With FIFO, the
  duplicate release is always processed before the new request.
* In RD, volatile deduplication and sequence-number-only receivers pass every
  network fault and fail only with crashes. This is the exactly-once
  problem that motivates Flink's checkpointing.
* Missing deduplication fails even under `normal`, because spontaneous
  retransmission is itself a source of duplicates.
* The SimPy simulator agrees with TLC on every variant tested. It found
  `volatile_dedup_only` under `crash_dup` in only 7 of 150 random runs, a
  concrete illustration of why exhaustive checking matters.

**Next.** Read Xia et al. (FMCAD 2025) in full. Run `pilot_llm` with one
model. Inspect 10 raw transcripts per strategy before scaling up.

---

### 2026-12-09 (evening) — Random-search pilot and negative-control correction

**Done.** The `pilot_random` experiment was run (180 runs, real TLC, ≈95 min on 2 cores):
uniform random sampling over the vocabulary, 30 runs per benchmark × fault
model, budget 10. Analysed with `veridist analyze pilot_random`.

**Observed (see `results/processed/pilot_random/report.md`).**

* Mutual exclusion is out of reach for random search under duplication
  (0/30 runs, 95% CI 0–11%) and dup_reorder (0/30), but not under normal
  (6/30). Reliable delivery is easier: 40% of runs under normal, 17–23% under
  duplication faults.
* H3-style result in the baseline: 28 of the 30 verified runs selected a
  candidate that failed held-out. Every failure was under an *unseen fault
  model* (39/60 checks). None was at a *larger scale* (0/60 checks). For these
  benchmarks, scaling up N/K did not break protocols that were correct at the
  training scale; new fault types did.
* Most failing random candidates deadlock rather than violate safety (e.g.
  ME/normal: 216 deadlocks vs 47 safety violations). The deadlock check carries
  much of the filtering.
* The differential test (simulator vs TLC) agreed in 60/60 pairs.

**Bug found by writing the report.** The cross-check table showed the
hand-written consensus `faulty.tla` with outcome SYNTAX_ERROR rather than an
Agreement violation. A trailing `\*` comment had swallowed the closing
parenthesis of the handler. `veridist validate` had accepted it because it
only required "not PASS" for faulty specs. **Both were corrected**: the spec now
violates Agreement, and `validate` requires SAFETY_VIOLATION. *Lesson:
validation criteria for negative controls must be as specific as for positive
ones.*

**Process note.** The pilot's `manifest.json` records `git_commit: null`
because the repository was not yet under version control when it ran.
Rerun the pilot after the first commit if exact provenance is needed.

**Next.** First commit. Then the LLM pilot (`pilot_llm`) with one model.

---

### 2026-12-13 — Phase 2 audit response and verification version 2

**Trigger.** An independent audit (Phase 2 document) raised six high-priority
issues. All changes are listed with evidence in `AUDIT_RESPONSE.md`. This
entry records the changes in methodology, in the order they were decided.

**Changes (before any new data were collected).**

1. Progress hierarchy: safety / progress / existential witness / liveness are
   checked and reported separately. Liveness under stated fairness was added
   to all benchmarks.
2. A new starvation defect (`discard_busy_requests`) satisfies safety and the
   existential witness in every fault model but starves a client.
3. While doing this, a flaw was found in the initial AI-assisted draft of
   v2 (never used for any experiment). Excusing "stuck after a loss" let an
   adversary lose a message *in* a stuck state to earn the excuse, and
   fairness on the whole `Next` would force such losses. TLC confirmed it:
   `never_releases` still passed under loss. Fix: separate `ProtocolNext` and
   `FaultNext`; check progress as `ENABLED <<ProtocolNext>>_vars`; put fairness
   on `ProtocolNext` only. The v1 deadlock check was not affected in the same
   way (finite fault budgets; checked with `never_acks` under crash/loss).
4. All 87 expected outcomes were re-derived; exactly the predicted two v1
   entries changed (`never_releases`/loss PASS→DEADLOCK, `never_grants`/loss
   VACUOUS→DEADLOCK). v1 expectations are frozen in `expected_outcomes_v1.yaml`.
5. Immutable manifests with configuration fingerprints; incompatible
   resumes are refused; git state per run; raw TLC output stored.
6. S2 now receives the same property information as S3; a history-only arm
   SH was added; prompt sizes and truncation are recorded.
7. Single-fault models with equal budgets; tiered (exploratory / confirmatory)
   held-out evaluation with scale-only / fault-only / scale+fault kinds.
8. Non-LLM baselines: counterexample-guided local search; exhaustive and
   sampled enumeration with property profiles and behavioural fingerprints.
9. Research question refocused on generalisation to unseen fault models
   (motivated by the exploratory pilot), `research_protocol.md` v2 written
   **before** any LLM run.

**Process notes.** The batch script's first launch had a log-path bug and was
stopped after 20 runs and resumed. The fingerprint was identical; the change
of commit is recorded in `results/raw/pilot_random_v2/invocations.jsonl`.

**Observation during the run (exploratory).** Fault models are not monotone:
an RD candidate verified under `dup_reorder` deadlocked under `dup1` (FIFO),
because a FIFO channel enables head-of-line blocking that reordering hides.

**Still required from the researcher:** see the checklists in
`research/formal_audit.md` §7 and `research/research_protocol.md` §11.

---

### 2026-12-13 (night) — Version 2 baseline results (exploratory)

* `pilot_random_v2` reproduced all 1,646 v1 candidates exactly. No training
  verdict flipped between pass and fail under v2; 11 failures changed category
  (SAFETY_VIOLATION→DEADLOCK) because safety and progress are now explored in
  one BFS.
* Held-out, random baseline: 30/30 verified candidates passed every
  larger-scale check, and 1/30 passed every unseen single-fault check.
* RD exhaustive enumeration (`dup1_reorder`): 414/10,368 pass; 530 distinct
  behaviours (42 passing); exact chance success in 10 draws 33.5%. The
  observed random rate of 9/30 is consistent with this.
* ME sample (2,000): 0 pass.
* Counterexample-guided local search did not beat random search on RD
  (5/30 vs 9/30). Under the pilot fault models it found the only ME protocols
  for `duplication` and `dup_reorder` (1/30 each), which generalised fully.
* Process: the dirty-tree guard refused the baseline experiments twice, both
  times after edits during AI-assisted development; recorded in `AUDIT_RESPONSE.md` §7.

**Open questions for the researcher.** Is a 33.5% chance rate on RD too easy
for a meaningful LLM comparison? Should RD's vocabulary be enlarged, or should
ME (where chance is about 0%) be the primary benchmark? This decision should be
taken and logged **before** `main_v2`.

---

### YYYY-MM-DD — Personal research entry (template)

**Done.**
**Observed.**
**Surprised by.**
**Decided / changed (and why).**
**Next.**

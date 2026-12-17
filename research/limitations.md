# Limitations and threats to validity

*Revised 2026-12-13 (verification version 2). Items resolved by the Phase 2
audit are marked **[v2]** with what changed; resolved does not mean the
limitation disappeared, only that it is now handled explicitly.*

## What a PASS means

* **Finite-instance model checking, not proof.** A PASS means TLC explored
  every reachable state of one finite instance (e.g. 2 clients × 2 requests,
  duplication budget 2) and found no violation. It says nothing directly
  about 100 clients or unbounded faults. Held-out scales test a little beyond
  training. Parameterised proofs (Ivy, endive, TLAPS) are future work.
* **Fault budgets.** Duplication, loss and crashes are bounded per execution
  (e.g. at most 2 duplications). A protocol can be correct with ≤2
  duplications and incorrect with 3.
* **Bounded channel indices.** Channel indices are quantified over constant
  ranges so that TLC can name actions. `TypeOK` checks that this bound always
  holds, so it is an assumption that is checked, not merely made.
* **[v2] Progress hierarchy.** v1 checked safety, TLC deadlock and an
  *existential* witness. v2 adds universal progress (liveness) under
  explicitly stated fairness assumptions and reports all four levels
  separately. Liveness holds only relative to the fairness assumption
  (`WF_vars(ProtocolNext)` for ME/RD, per-action weak fairness for
  consensus); a different, weaker assumption could change verdicts.
* **[v2] Message loss in ME.** ME has no retransmission. v1 disabled
  deadlock checking under loss. v2 checks progress in every fault model and
  excuses a stuck state only after an actual loss. Any bug that manifests only
  after a loss is therefore excused in ME. RD has retransmission and loss
  budgets ≤ Retries, so it has no excuse.
* **Fault models are not monotone.** A FIFO channel is not "fewer faults"
  than a reordering one: FIFO enables head-of-line blocking (a deferred
  message blocks later ones). A protocol verified under `dup_reorder` can
  deadlock under `dup1` (observed in pilot_random_v2). "Harsher" is not a
  total order on fault models, and held-out results must be read per
  configuration.

## Construct validity

* **Constrained vocabulary.** Models choose from 2–5 guards and effects per
  handler. This measures protocol *design within a sketch*, not open-ended
  invention. The search spaces (10k–105k candidates) are small enough for
  random search to succeed sometimes; `pilot_random` quantifies this. Results
  may not transfer to free-form TLA+ or to real code.
* **Benchmarks and their deliberately defective variants were developed with AI assistance.** Independent owner review remains outstanding.
  They may be easier or harder for LLMs than natural tasks. Models may also
  have seen classic protocols (Paxos in particular) in training. Consensus is
  therefore the benchmark most likely to be affected by recall rather than
  reasoning.
* **Feedback formats.** S2 truncates long traces; S3 uses this project's own
  normalisation. Another structured format could perform differently. "S3 > S2"
  would be evidence about *this* format.

## Internal validity

* **Model nondeterminism and drift.** Provider models change, and seeds are
  not honoured by every API. Mitigations: exact model ids are logged per
  attempt, run order is interleaved across strategies, and raw responses are
  stored so analyses can be replayed (`ReplayClient`).
* **[v2] Conversation-history confound.** The SH arm (history without any
  verifier information) separates the history effect (S0 vs SH) from the
  feedback effect (SH vs S1–S3).
* **[v2] S2 vs S3 content.** S2 and S3 now receive identical property
  information; they differ only in trace representation. The traces themselves
  still differ in length; an equal character budget can be imposed
  (`feedback_char_budget`). Prompt and feedback sizes are recorded per attempt.
* **Caching.** Identical candidates within a run reuse the verification
  result (TLC is deterministic). Cached checks count as attempts with zero
  TLC time.

## Statistical conclusion validity

* With 10 runs per arm, only large effects are detectable. All proportions
  are reported with Wilson intervals and differences with Newcombe intervals,
  regardless of significance.
* Many comparisons: Holm correction within each (benchmark, fault, model)
  family. Comparisons across families are descriptive.

## External validity

* Three small protocols; no real implementation code; no Byzantine faults;
  no timing assumptions; no reconfiguration.
* The connection to Flink-style failure transparency (Veresov et al. 2024) is
  motivational. RD is a toy model of effectively-once sinks, not a model of
  Flink.

## Baselines

* **[v2]** Non-LLM baselines exist: uniform random, counterexample-guided
  local search, exhaustive enumeration of RD, and a 2,000-candidate sample of
  ME. The local search is one reasonable heuristic among many. It is not
  PolySemist (Egolf & Tripakis 2025), which has not yet been run on these
  benchmarks.
* Behavioural equivalence is measured by labelled state-graph fingerprints on
  the training instance. This over-approximates distinctness (protocols
  differing only in unread state count as distinct) and says nothing about
  other instances.

## Simulation

* The simulator realises a subset of the TLA+ behaviours (random delays,
  timeouts and fault placement). Agreement with TLC is supporting evidence
  for both implementations, not proof of equivalence; the absence of
  simulated violations predicts nothing.

## Engineering limitations

* Simulation semantics are implemented for ME and RD only (not consensus).
* The unrestricted-TLA+ ablation (H4) is designed but not implemented.
* **[v2]** Exhaustive enumeration is run for RD (one fault model) and
  sampled for ME. Consensus is not enumerated.
* Provider integrations are implemented but not yet validated against real
  APIs (no keys available to the assistant); `veridist smoke` must be run
  first.

# Literature review

*Status: working draft, revised 2026-12-13 in response to the Phase 2 audit.
Every entry was checked against the publisher or arXiv page. The comparison
matrix (§7) states, per paper, whether a cell comes from the **full text**
(read by the AI assistant from the arXiv HTML version) or only the
**abstract**. **None of these papers has yet been read in full by the human
researcher** — that reading is still required (see §8).*

## 1. Positioning

This project sits where three lines of work meet:

1. **Formal foundations of fault tolerance in distributed dataflow**: what it
   means for failure handling to be correct.
2. **Automated synthesis of distributed protocols** with a model checker in
   the loop (CEGIS, sketching).
3. **LLMs combined with formal verifiers** for specifications, invariants and
   proofs.

Counterexample-guided synthesis of distributed protocols already exists (2).
LLM-plus-verifier loops already exist (3), including LLM synthesis of TLA+
protocol sketches (Egolf, Zhou, Tripakis, FMCAD 2026) and TLC-counterexample
repair of LLM-designed coordination protocols (TraceFix, CAIS 2026). **This
project claims none of these ideas, and does not claim that combining LLMs,
TLC, counterexamples and distributed protocols is new.**

The revised focus (Phase 2) is narrower. It asks whether counterexample-guided
LLM generation produces protocols that **generalise to unseen fault models**,
or whether it mainly optimises for the configurations seen during
refinement. It compares this against independent generation, a history-only
control and non-LLM search, with exhaustive ground truth on small spaces.
Whether this is a genuine gap remains a hypothesis until the closest papers
have been read in full by the researcher (§8).

## 2. Core references (from the research plan)

### 2.1 Veresov, Spenger, Carbone, Haller — *Failure Transparency in Stateful Dataflow Systems* (ECOOP 2024)

LIPIcs vol. 313, ECOOP 2024, paper 42. DOI `10.4230/LIPIcs.ECOOP.2024.42`.
Extended technical report: arXiv:2407.06738. All authors are at KTH, with
Carbone also at RISE.

*What it does.* The paper models Apache Flink's failure recovery in a
small-step operational semantics, defines failure transparency through
*observational explainability* (executions with failures must be explainable
by failure-free executions with the same observations), and proves failure
transparency for the implementation model. **[to read in full: proof technique, and
which assumptions about storage/channels are made]**

*Relevance.* Benchmark 2 (`reliable_delivery`) is a deliberately small,
model-checkable version of the same concern. Its main finding so far is that
protocols correct under every network fault become incorrect once the
receiver can lose volatile state, which mirrors why Flink needs durable
checkpoints. The ECOOP paper proves a property of a real system's recovery
mechanism. This project does something weaker: it checks finite instances of
toy protocols that models generate. The connection should be stated as
motivation, not as equivalence.

### 2.2 Egolf, Schultz, Tripakis — *Efficient Synthesis of Symbolic Distributed Protocols by Sketching* (FMCAD 2024)

arXiv:2405.07807. Tool: **Scythe**.

*What it does.* Synthesises completions of protocol *sketches* (TLA+
protocols with holes for guards and updates, each with a grammar), using a
syntax-guided and counterexample-guided loop with an equivalence-reduction
technique that shrinks the candidate space. The authors describe it as the
first synthesis tool for TLA+. Evaluated on distributed protocol benchmarks,
including a Raft-based reconfiguration protocol.

*Relevance.* VeriDist's candidate representation is essentially a sketch:
fixed environment, handler "holes", and a finite vocabulary per hole. The
difference is the **learner**. Scythe uses a systematic enumerator with
pruning. VeriDist studies LLMs as the learner and asks how they should be
given the verifier's counterexamples. A natural extension is to run Scythe's
benchmarks with LLM learners, or VeriDist's benchmarks with Scythe.

### 2.3 Egolf, Tripakis — *Accelerating Protocol Synthesis and Detecting Unrealizability with Interpretation Reduction* (TACAS 2025)

TACAS 2025, LNCS vol. 15697, Springer. DOI `10.1007/978-3-031-90653-4_8`;
arXiv:2501.14585.

*What it does.* Introduces *interpretation reduction*: candidate expressions
that evaluate identically under the interpretations seen so far are treated
as equivalent, so redundant candidates are never enumerated. Combined with
exact generalisation of counterexamples, this speeds up CEGIS-style synthesis
of TLA+ protocols and lets the tool recognise *unrealizable* sketches (no
completion exists).

*Relevance.* (a) It sets a strong non-LLM baseline for search efficiency.
Any claim that LLM feedback is "efficient" must be compared with systematic
synthesis, not only with random sampling. (b) Unrealizability matters for
benchmark design. Before running LLM experiments, each benchmark/fault
combination must be confirmed realizable within the vocabulary; the reference
protocols serve as witnesses of this.

## 3. Synthesis and verification of distributed protocols (background)

* **TLA+ and TLC.** L. Lamport, *Specifying Systems* (Addison-Wesley, 2002);
  Y. Yu, P. Manolios, L. Lamport, *Model Checking TLA+ Specifications*
  (CHARME 1999). TLC explores the reachable states of a finite instance and
  returns a shortest counterexample behaviour (breadth-first) when an
  invariant fails.
* **Sketching / CEGIS.** A. Solar-Lezama et al., *Combinatorial Sketching for
  Finite Programs* (ASPLOS 2006). This is the learner–verifier loop this
  project instantiates with LLM learners.
* **Inductive invariant inference** (related but different goal: proving a
  *given* protocol correct for all sizes). Examples: Ivy (Padon et al., PLDI
  2016); I4 (Ma et al., SOSP 2019); DistAI (Yao et al., OSDI 2021); endive
  (Schultz, Dardik, Tripakis, FMCAD 2022). These are relevant to the main
  limitation of this project: finite-instance checking is not a proof. A
  follow-up could try to prove the selected protocols correct using these
  tools.

## 4. LLMs with formal verifiers (recent; fast-moving)

* **Lemur** — H. Wu, C. Barrett, N. Narodytska, *Lemur: Integrating Large
  Language Models in Automated Program Verification* (arXiv:2310.04870;
  ICLR 2024). A sound calculus in which an LLM proposes invariants and a
  verifier checks them. Program verification rather than protocol synthesis.
* **LLM-guided invariant synthesis for distributed systems** — Y. Xia et al.,
  *Guiding Likely Invariant Synthesis on Distributed Systems with Large
  Language Models* (FMCAD 2025). The study uses counterexample-driven revision
  loops with Promela/Spin. It reports that direct LLM generation was less
  effective than symbolic synthesis, while counterexample-based revision
  frameworks helped. **[to read in full]** This is the closest methodological
  relative to H1/H2 found so far. It must be discussed in the report and
  differentiated (protocol design vs invariants; TLA+/TLC; controlled
  comparison of feedback *formats*).
* **IC3 + LLM invariants** — *Synthesizing Inductive Invariants for
  Distributed Protocols via IC3 and Large Language Models* (arXiv:2605.24619,
  May 2026). **[to read in full]**
* **NL→TLA+ generation** — *Can LLMs Write Correct TLA+ Specifications?*
  (arXiv:2606.05792, June 2026); *TLA+-Bench* (arXiv:2607.23425, 2026),
  which reports that models produce syntactically valid TLA+ far more often
  than correct TLA+. **[to read in full]** These motivate VeriDist's design
  decision to **not** let models write TLA+ in the main experiments: free-form
  generation would mix "cannot write TLA+" with "cannot design the protocol".
  The planned unrestricted-TLA+ ablation (research plan §7) should be
  compared with these results.
* **LLMs and TLAPS proofs** — Y. Zhou, S. Tripakis, *Towards Language Model
  Guided TLA+ Proof Automation* (arXiv:2512.09758); Y. Zhou,
  *Retrieval-Augmented TLAPS Proof Generation with LLMs* (arXiv:2501.03073).
  **[to read in full]**

## 5. Gap this project addresses (superseded by §1 and §7; kept for history)

Existing work either (a) synthesises protocols with systematic search
(Scythe, interpretation reduction), (b) uses LLMs with verifier feedback for
invariants/proofs/specifications, or (c) evaluates LLM-written TLA+. In the
sources reviewed so far, no study isolates **the format of counterexample
feedback** (none / category / raw trace / structured trace) as an
experimental variable for LLM-based *protocol design*, with exhaustively
established ground truth and held-out generalisation tests. This is a narrow
gap. It must be re-validated against a systematic search (Google Scholar,
DBLP, arXiv cs.DC/cs.LO/cs.SE 2024–2026, "LLM" + "TLA+"/"protocol
synthesis"/"counterexample") before any novelty claim is made.

## 7. Related-work comparison matrix

Legend: **[F]** from the full text (arXiv HTML, read by the AI assistant on
2026-12-13); **[A]** from the abstract/landing page only; **—** not reported;
**?** not determined yet.

| | Problem | Search representation | Feedback to the learner | Properties checked | Benchmarks | Baselines | Generalisation methodology | Limitations relevant here |
|---|---|---|---|---|---|---|---|---|
| **Scythe** (Egolf, Schultz, Tripakis, FMCAD 2024) [A] | complete TLA+ protocol sketches | holes + grammars (syntax-guided) | counterexamples to an enumerative learner, equivalence reduction | TLA+ properties via TLC | distributed protocols incl. Raft reconfiguration | prior synthesis tools | parameterised protocols are synthesised; how instances are checked: ? | no LLM |
| **PolySemist** (Egolf, Tripakis, TACAS 2025) [A] | same, faster; detects unrealizability | sketches + grammars, interpretation reduction | counterexample-guided enumeration | TLA+ properties via TLC | as above | Scythe | ? | no LLM |
| **Can LLMs Perform Synthesis?** (Egolf, Zhou, Tripakis, FMCAD 2026) [F, protocol domain] | LLMs vs symbolic tools on four synthesis domains incl. TLA+ protocol sketches | prompt lists holes, grammars, properties, JSON output; outputs checked against the grammar | **none**: same prompt each iteration; Qwen iterated until solution or 10 min, GPT-5 one query | TLC + grammar verifier | 171 sketch benchmarks, 7 protocols | PolySemist (enumerative CEGIS) | parameters finitised to fixed values; no generalisation test reported | no feedback studied; Qwen repeats itself (7,326 distinct of 16,824 responses) |
| **TraceFix** (Xia, Li, Ehsan, Ortiz, CAIS 2026) [F] | LLM-designed multi-agent coordination protocols | topology IR (JSON schema) + PlusCal processes | TLC counterexample + topology + PlusCal source to a repair agent; trace format not specified | safety only (mutual exclusion, deadlock freedom, no orphan locks, channel drainage, types, queue bounds); liveness not checked | 48 tasks, 16 scenario families | runtime variants; verified-vs-unverified ablation | queue-bound sensitivity on 5 tasks; 0–2 injected faults; generalisation to other design models open | no feedback-format comparison, no no-feedback repair ablation, one design LLM |
| **Can LLMs Write Correct TLA+ Specifications?** (Bisharat et al., 2026) [A] | NL → full TLA+ specs | free-form TLA+ | "progressive prompting" (details ?) | SANY + TLC | 205 specs, 30 LLMs | across models/prompting strategies | — | up to 26.6% syntactic and only 8.6% semantic correctness, which supports constraining the representation |
| **IC3Syn** (2026) [A] | inductive invariants for given protocols | invariants proposed by LLM inside IC3 | IC3 counterexamples-to-induction | inductive invariants (TLA+) | 29 protocols | Endive, IC3PO, SWISS, DistAI | — | verification, not protocol design |
| **Xia et al., FMCAD 2025** [A] | likely invariants for distributed systems | invariants | counterexample-driven revision | Promela/Spin | ? | symbolic synthesis | ? | invariants, not protocol design |
| **Failure transparency** (Veresov, Spenger, Carbone, Haller, ECOOP 2024) [A] | prove Flink-style recovery failure-transparent | small-step operational semantics | — (proof) | observational explainability | Flink model | — | proof for the model, not finite instances | motivates RD; not comparable as a method |
| **VeriDist AI (this project)** | design handlers within a trusted sketch | vocabulary identifiers only (JSON); no TLA+ written by the model | S0 none; SH history only; S1 category; S2 property + raw trace; S3 property + structured trace | safety, progress (`ProgressPossible`), existential witness, liveness under stated fairness | 3 small benchmarks (10k–105k candidates) | uniform random, counterexample-guided local search, exhaustive enumeration (RD) | held-out tiers (exploratory vs confirmatory) × scale-only / fault-only / scale+fault, never fed back | toy protocols; finite instances; project-defined benchmarks; LLM results pending |

**Consequences for this project.**

1. Egolf et al. 2026 already compare LLMs with symbolic synthesis on TLA+
   sketches, without verifier feedback. VeriDist's distinct elements are the
   controlled feedback arms (incl. the SH control and content-equivalent
   S2/S3), progress/liveness criteria beyond safety, and tiered held-out
   evaluation across fault models.
2. TraceFix feeds TLC counterexamples to an LLM but reports no comparison of
   feedback formats and no no-feedback ablation. That is exactly the
   comparison VeriDist is designed to make.
3. A reviewer from either group would ask: (a) why not use their
   benchmarks? (b) how does the LLM compare with PolySemist on the same
   space? Both should be addressed: (a) by porting at least one of their
   sketch benchmarks; (b) by running PolySemist (or the local enumeration
   baseline) under equal budgets.

## 8. Reading log

| Date | Paper | Status | Notes |
|---|---|---|---|
| 2026-12-09 | Veresov et al. ECOOP 2024 | abstract + intro | |
| 2026-12-09 | Egolf et al. FMCAD 2024 | abstract | |
| 2026-12-09 | Egolf & Tripakis TACAS 2025 | abstract | |
| | Xia et al. FMCAD 2025 | located | |
| 2026-12-13 | Egolf, Zhou, Tripakis, FMCAD 2026 (arXiv:2603.20264) | protocol-synthesis section read by AI assistant | **closest related work; must be read in full by the researcher** |
| 2026-12-13 | TraceFix, CAIS 2026 (arXiv:2605.07935) | read by AI assistant | second-closest |
| 2026-12-13 | Bisharat et al. 2026 (arXiv:2606.05792) | abstract | |
| 2026-12-13 | IC3Syn (arXiv:2605.24619) | abstract | |

# Response to the Phase 2 audit (scientific validity and reproducibility)

*Date: 2026-12-13. Prepared by the AI coding assistant that implemented the
changes. Every row names the change and its evidence (a test, a recorded TLC
run or a data file). Nothing here is a claim of human review: items that need
the researcher's own judgement are listed in §8.*

**Historical document.** This describes the earlier Phase 2 snapshot, before the subsequent local-model pilot. The current README and recorded results supersede historical statements that no LLM experiments had been run.

**Commits.** Pre-audit state: `c636b6a`. Audit changes: `cf4610b` (verification
v2, provenance, methodology, baselines), `bf32be6` (batch script fix),
`72456a5` (analysis, exports, docs), `4f6a35b` (import fix), `9c9bb93`
(export text; experiments `baselines_v2` and `baselines_cex_v2` ran from this
clean commit), `2c5d3bc` (results), then report and documentation commits. v1
data (`results/raw/pilot_random`) are unchanged.

**Which commit produced which data.** `pilot_random_v2`: started at `bfe03c8`,
resumed at `bf32be6` (identical fingerprint). `baselines_v2`,
`baselines_cex_v2`: `9c9bb93`. RD enumeration, ME sample, state-space bounds:
started at `72456a5`. The tree became dirty during their run because of
documentation and analysis-script edits; the enumeration code did not change
(`meta.json` records the dirty flag).

**Test evidence.** 186 tests (78 without TLC, 108 with real TLC), all passing
on the final code (re-run after the last code change); `veridist validate`:
**93/93** expected outcomes confirmed under verification v2
(`results/processed/benchmark_validation_v2.json`).

---

## 1. Correctness and formal verification (P0)

| # | Finding | Severity | Change | Evidence |
|---|---|---|---|---|
| 1.1 | Non-vacuity is existential, not universal progress (audit issue 1) | high | Four verification levels reported separately (safety, progress, existential witness, liveness); liveness properties added for all benchmarks under explicit, justified fairness (`formal_audit.md` §1, §4). | `ConfigVerification.checks`; `test_reference_protocols_satisfy_liveness_under_fairness` |
| 1.2 | Defects that progress for some participants but not others | high | New defect `discard_busy_requests` (ME): satisfies safety **and** the existential witness in all 5 fault models, starves a client; caught as a progress failure. v1 would have **passed** it under `loss`. | `test_existential_progress_is_not_universal_progress` (3 fault models); expected_outcomes.yaml |
| 1.3 | Deadlock checking disabled for ME under loss | high | Progress is checked in every fault model; a stuck state is excused only after an **actual** loss. Two v1 verdicts change as predicted (`never_releases`/loss PASS→DEADLOCK; `never_grants`/loss VACUOUS→DEADLOCK). | expected_outcomes.yaml header; `expected_outcomes_v1.yaml` frozen |
| 1.4 | (found during the response) An enabled fault step can mask or excuse a stuck protocol; fairness on all of `Next` would force faults | high | Templates split `ProtocolNext`/`FaultNext`; progress = `ProgressPossible == ProgressExcused \/ ENABLED <<ProtocolNext>>_vars`; fairness on `ProtocolNext` only. The v1 deadlock check was shown **not** to miss these deadlocks (finite fault budgets); the flaw was real only in a first v2 draft, which was never used for data. | `test_enabled_fault_steps_cannot_mask_or_excuse_a_stuck_protocol`; `test_fairness_never_forces_faults`; `formal_audit.md` F3 |
| 1.5 | Properties satisfied by construction | medium | Single-pass property profiling records **all** violated properties per candidate (TLC registers + POSTCONDITION, no early stop). Exhaustive RD enumeration measures how often each property is violated and how often it is the *only* violation. `NoUnauthorizedDelivery` is never violated: it holds by construction and is now reported as a regression guard, not a discriminating property. | `results/enumeration/reliable_delivery/dup1_reorder/summary.json`; `test_property_profile_reports_all_violations_and_is_deterministic` |
| 1.6 | Audit every template, invariant, ghost variable, network assumption | high | `research/formal_audit.md`: assumptions per benchmark, findings F1–F10, lemmas L1–L4 (channel bounds, absence of non-stuttering cycles, one `2a` per ballot), and a review checklist for the researcher. | formal_audit.md |
| 1.7 | Document finite-state bounds; no general proof claims | medium | Every verdict is stated as finite-instance. The bounds table lists all 32 training/exploratory/confirmatory configurations with constants, the reference protocol's reachable states (47 to 580,552) and TLC time. **The reference protocol passes every one of them**, so every held-out configuration is realizable and a held-out failure is never due to an impossible configuration. | `results/processed/state_space_bounds.csv` |
| 1.8 | Simulator ↔ TLA+ correspondence | medium | Correspondence table and the direction of the relation (simulation ⊆ TLA+ behaviours) documented; agreement is labelled supporting evidence only. | formal_audit.md §6; limitations.md |
| 1.9 | Re-run validation and tests | — | Done at `72456a5`. | see header |

Additional verified observation (from v1→v2 on identical candidates): no
training verdict of the 1,646 random candidates changed from pass to fail or
back. 11 failures changed **category** (SAFETY_VIOLATION→DEADLOCK) because
safety and progress are now explored in one breadth-first search, which
reports the shallowest violation. The "first violated property" therefore
depends on check order; analyses of *which* property fails now use the full
property profiles. (`results/processed/pilot_random_v1_vs_v2/summary.md`)

## 2. Experiment provenance (P0, audit issue 2)

| # | Finding | Change | Evidence |
|---|---|---|---|
| 2.1 | `manifest.json` rewritten on every invocation | Written once (atomic, read-only file mode); never rewritten. | `test_manifest_is_written_once_and_resume_with_same_config_is_allowed` |
| 2.2 | Resume after configuration change | Configuration fingerprint (experiment parameters, resolved model ids, verification profile, JVM flags, timeout, benchmark versions and trusted-file hashes, per-benchmark verification-scale hash, `fault_models.yaml` and `benchmarks.yaml` hashes, prompt-template hashes, TLC jar checksum). Mismatch ⇒ `IncompatibleResume` naming the differing keys. Legacy (v1) directories cannot be resumed. | `test_resume_with_changed_configuration_is_refused`, `test_legacy_manifest_cannot_be_resumed`, `test_global_configs_are_part_of_the_experiment_fingerprint` |
| 2.3 | Git commit and dirty state | Recorded per invocation (`invocations.jsonl`), per run and per attempt; a dirty tree in src/benchmarks/configs/prompts/scripts is refused unless `--allow-dirty` (recorded). This guard fired during the response itself (§7). | `test_dirty_tree_is_refused_unless_allowed`; `results/logs/failed_starts/` |
| 2.4 | Dependency versions, TLC checksum, seeds, prompts | In the manifest (dependencies, Java, platform); seeds per run; prompts content-addressed. | manifest.json of every v2 experiment |
| 2.5 | Preserve raw TLC output | Every TLC run's stdout stored gzip-compressed, content-addressed (`tlc/`); compiled specs in `specs/`. | `test_runs_carry_provenance_and_raw_tlc_output_is_stored` |
| 2.6 | Preserve pilot data; new versioned pilot | `pilot_random` untouched. `pilot_random_v2` uses `seed_namespace: pilot_random` and reproduces **all 1,646 candidates exactly** (fingerprint-identical). | `results/processed/pilot_random_v1_vs_v2/summary.md` |

## 3. Experimental methodology (P0, audit issue 3)

| # | Finding | Change | Evidence |
|---|---|---|---|
| 3.1 | S3 had property information S2 lacked | S2 and S3 receive the **identical** property section (name + TLA+ definition, incl. progress/liveness/vacuity cases); they differ only in trace representation. | `test_s2_and_s3_receive_identical_property_information` |
| 3.2 | History vs feedback confound | New arm **SH** (history, no verifier information). Contrasts: S0 vs SH (history), SH vs S1 (category), S1 vs S2 (counterexample), S2 vs S3 (representation). | `test_history_only_arm_contains_no_verifier_information` |
| 3.3 | Prompt length / tokens | Per attempt: prompt characters, number of messages, feedback characters, provider token counts; optional equal character budget for S2/S3 (`feedback_char_budget`). | `test_attempts_record_prompt_size`, `test_feedback_char_budget_applies_equally_to_s2_and_s3` |
| 3.4 | Error categories | `RESPONSE_TRUNCATED` separated from `SCHEMA_ERROR`; INFRA_FAILURE runs reported per condition with a worst-case bound (`infra_failures.csv`). | `test_truncated_responses_are_their_own_category` |
| 3.5 | Pre-specified comparisons | `research_protocol.md` v2: primary H3 (paired scale-only vs fault-only, exact McNemar; robust success, Fisher + Holm), secondary H1/H2; sizing and exclusion rules fixed **before** any LLM run. | research_protocol.md §4–§7 |
| 3.6 | Equal budgets | Budget 10 for every arm and baseline. | configs/experiments.yaml |

## 4. Non-LLM baselines (P1, audit issue 4)

| # | Item | Status | Evidence |
|---|---|---|---|
| 4.1 | Deterministic enumeration | `src/veridist/search/space.py` (canonical order, indexing, neighbourhoods), `EnumerationClient` | `test_candidate_space_enumeration_roundtrip_and_neighbours` |
| 4.2 | Counterexample-guided non-LLM search | `CexLocalSearchClient` (one-decision change in handlers implicated by the counterexample, tabu, restarts). **Results (exploratory, 30 runs per cell):** under `dup1_reorder`, RD: random 9/30 (30%, 95% CI 17–48%; matches the exact chance probability of 33.5%), cex search 5/30 (17%, 7–34%); ME: 0/30 for both. Under the pilot fault models (`baselines_cex_v2` vs `pilot_random_v2`): cex search verified 24/180 runs vs 30/180 for random, and found ME protocols under `duplication` and `dup_reorder` (1/30 each) where random found none; those 2 protocols passed every held-out configuration. No evidence that this simple counterexample-guided heuristic beats chance on these spaces; the differences are within sampling noise. | `results/processed/baselines_v2/`, `results/processed/baselines_cex_v2/`; `test_cex_local_search_never_repeats_and_focuses_on_implicated_handler` |
| 4.3 | Exhaustive enumeration of RD | All 10,368 candidates under `dup1_reorder` (8,363 s of TLC time, 0.81 s/candidate, 0 inconclusive). **414 pass (3.99%)**. Exact probability that uniform random search succeeds within 10 draws: **33.5%**. | `results/enumeration/reliable_delivery/dup1_reorder/summary.json` |
| 4.4 | Representative subset (ME) | Uniform sample of 2,000 / 34,992 under `dup1_reorder`: **0 pass** (95% upper bound on the pass fraction ≈ 0.19%; the reference protocol shows the space is non-empty). Chance success within 10 draws is therefore below ≈ 2%. | `results/enumeration/mutual_exclusion/dup1_reorder_sample2000/summary.json` |
| 4.5 | Syntactic vs semantic distinctness | Behavioural fingerprint = hash of TLC's labelled state graph (content-based, deterministic). RD: the 10,368 syntactically distinct candidates produce only **530 distinct behaviours**; the 414 passing candidates only **42**. ME sample: 2,000 candidates, 327 behaviours. | same files |
| 4.7 | Which properties discriminate (all violations per candidate) | **RD (all 10,368):** `ProgressPossible` violated by 8,514 and the **only** violation for 6,392 (62% of the space); `AckIntegrity` 2,186 (sole 662); `NoDuplicateEffects` 1,536 (sole 128); `TypeOK` 948 (**never** sole); `NoUnauthorizedDelivery` **0** (by construction). **ME (sample of 2,000):** `ProgressPossible` 1,660 (sole 1,570); `MutualExclusion` 387 (sole 160); `RequestIntegrity` 247 and `ReleaseIntegrity` 44, **never** sole under `dup1_reorder`; `TypeOK` 0. `ReleaseIntegrity` is the sole violation for the hand-written stale-release defect only under `dup_reorder` (two duplications). Its discriminating power therefore depends on the fault budget. | same files |
| 4.8 | Do the witness and liveness add discrimination? | RD, whole space: **0** candidates pass safety and progress but are vacuous, and **0** pass the witness but fail liveness. This confirms formal_audit.md F8 for RD: on this instance, progress implies both non-vacuity and liveness. | same file |
| 4.6 | Comparable budgets | same 10-candidate budget; TLC time recorded per attempt | runs.csv |

## 5. Generalisation (P1, audit issue 5)

| # | Item | Change | Evidence |
|---|---|---|---|
| 5.1 | Separate fault effects | Single-fault models with equal budgets (`dup1`, `reorder`, `loss1`, `crash1`) and budget-1 combinations; v1 models kept for provenance. | `test_single_fault_models_have_equal_budgets` |
| 5.2 | Development / exploratory / confirmatory | `configs/benchmarks.yaml`: training; exploratory tier (evaluated after each run); confirmatory tier (only via `veridist confirm`, written once, exclusive create). | `test_held_out_tiers_are_disjoint_and_typed`; `src/veridist/experiments/confirm.py` |
| 5.3 | Scale-only, fault-only, scale+fault | Each held-out record carries `tier` and `kind`. | runs.jsonl `held_out[*]` |
| 5.4 | Comparable criteria | Same v2 levels everywhere; the single documented asymmetry is ME's loss excuse. | experiment_design.md §3 |
| 5.5 | Safety vs progress | Held-out failures split into safety and progress, reported separately. | report.md "Generalisation" |
| 5.6 | Conditional vs unconditional | Conditional (among verified) and unconditional robust success (over all runs), both with Wilson CIs. | summary.csv `robust_success_rate` |
| 5.7 | Pilot as exploratory | All existing results labelled exploratory; confirmatory tier untouched by any run so far. | experiments.yaml descriptions |

**Exploratory finding** (random baseline, `pilot_random_v2`): all 30
verified candidates passed every scale-only check, but only 1 passed every
unseen single-fault check. Within runs all discordant pairs favour scale
(e.g. RD/normal: 12 vs 0, exact McNemar p = 0.0005). Unconditional robust
success: 1/180 runs. Fault models are **not monotone**: candidates verified
under `dup_reorder` deadlocked under `dup1`, because FIFO channels allow
head-of-line blocking that reordering hides.

## 6. LLM experiments (P1, audit issue 6)

| # | Item | Status |
|---|---|---|
| 6.1 | Exact model ids, API compatibility | `veridist smoke <model>` implemented (records reported model id, finish reason, usage, structured-output mode, schema validity). **Not run: no API keys available to the assistant.** |
| 6.2 | Sampling parameters, structured output | per-model `omit_temperature`; Anthropic now uses a forced tool call with the JSON Schema (previously prompt-only); differences documented (experiment_design.md §7). |
| 6.3 | Truncation, finish reasons, metadata | recorded per attempt; truncation is a separate category. |
| 6.4–6.7 | pilot_llm_v2, main_v2, generalisation | **not run.** No LLM result exists in this repository. |

## 7. Process deviations during this response (recorded, not hidden)

1. The first launch of the batch script had a log-path bug. It was stopped
   after 20 `pilot_random_v2` runs and resumed with an identical fingerprint;
   both invocations are in `invocations.jsonl`.
2. During `pilot_random_v2`, analysis-only modules (`analysis.py`,
   `statistics.py`, export scripts) were edited. They are not imported by the
   experiment runner, so they cannot have affected its results. The edits
   made the tree dirty, and the dirty-tree guard then correctly refused to start
   `baselines_v2` and `baselines_cex_v2` (`results/logs/failed_starts/`). The
   batch script also logged their exit code as 0 because `$?` was read after a
   command substitution; this was fixed. The same refusal happened a second
   time after another edit to the export script. Both experiments then ran from
   clean commit `9c9bb93`. The empty directories created by the refused starts
   (no manifest, no data) were removed.
3. A lint auto-fix had removed an import used later (`CONDITION`); found when
   running the analysis and fixed in `4f6a35b`. No experiment code was affected.

## 8. Outstanding research-owner actions

These cannot and must not be produced by the assistant:

- [ ] Independent review of every TLA+ template, property and lemma (`formal_audit.md` §7).
- [ ] Approval of `research_protocol.md` v2 (§11) **before** `main_v2`.
- [ ] Full reading of the closest papers, especially Egolf, Zhou & Tripakis (FMCAD 2026) and TraceFix (CAIS 2026), and rewriting the related-work section in your own words.
- [ ] API keys, `veridist smoke`, `pilot_llm_v2`, and the sizing decision.
- [ ] Interpretation, discussion and conclusions in the report (blue boxes).
- [ ] An honest contribution statement (`research/contribution_statement.md`).
- [x] Project owner name entered in LICENSE, CITATION.cff, pyproject.toml and the draft report. No independent research review is implied.

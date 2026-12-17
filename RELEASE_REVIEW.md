# VeriDist AI v0.1 — pre-publication review

**Status: private review candidate. Do not represent it as a peer-reviewed
publication or a complete research result.**

## Recovery and verification

This copy is based on the existing VeriDist_AI_Final.zip, not rewritten from a
description. The source archive is unchanged; its SHA-256 is recorded in
research/review_metadata.json. Archived provenance commit IDs remain as
recorded, but the zip does not include Git history. Later separately archived
FACS v3 experiments have not been incorporated or independently assessed.

The original archive had CRLF line endings on the trusted specifications.
Restoring LF restored all 12 historical trusted hashes without changing their
logical content. A .gitattributes file enforces LF checkout for text source
files; archived results are kept as data.

Fresh checks for this review:
- All three trusted-file manifests passed.
- Python syntax parsed for 52 source, testing and script files.
- Fast pytest suite: 81 passed, 108 TLC tests deselected.
- Fresh TLC expected-outcome validation: 93/93, zero mismatches
  (47 mutual exclusion, 37 reliable delivery, 9 consensus).
- Stored pilot/validation counts independently checked against JSONL/JSON.
  Run python scripts/check_archived_evidence.py from the project root.
- Full TLC-dependent pytest suite was not completed at packaging time.
  Historical 186/186 suite result is recorded in AUDIT_RESPONSE.md;
  it is not a new test result.

Fresh expected-outcome records are in results/release_review_validation/.
The downloaded TLC binary SHA-256 differs from the historical binary; both
hashes are recorded in review_metadata.json. New validation does not
reproduce historical timings or claim same-binary reproducibility. Java 21
and Python 3.12.16 were used for this check, rather than the archived Python
3.13 environment. Exact original dependencies are listed in requirements.txt.

## Privacy and provenance

The review copy replaces personal Windows and POSIX home-directory usernames
in text and compressed log files with REDACTED. No result verdict, run
identity, selected fingerprint, or recorded scientific count was intentionally
changed. These are privacy-transformed copies, not byte-identical raw logs.
The private source archive is preserved. Credentials matching common API key,
GitHub token, AWS access key and private-key patterns were not found; this is
not proof that all sensitive material is absent. Complete the human privacy
and third-party intellectual-property review before making the repository
public. Derived binary figures, PDFs, databases and Parquet files were left
out of this copy, alongside downloaded tools and caches. Recreate the
derived outputs from the retained raw data and scripts as needed; draft
reports and related-work citations require owner review.

## Scientific interpretation

The local-model results are exploratory. Five passing training runs correspond
to three distinct fingerprints, not five independent distinct protocols. The
five runs passed 20 held-out network/scale configuration checks and failed
all 10 crash-recovery checks. Four successes were on the initial generation;
the remaining success followed schema correction rather than formal-trace
repair. The pilot does not demonstrate a causal advantage for counterexample
feedback. Validation establishes bounded expected regression outcomes, not
unbounded protocol correctness.

## Owner review before publication

- Review and approve the contribution statement. The records describe
  substantial AI-assisted implementation, experimental design and analysis,
  with owner-run local experiments and provision of logs. Do not conflate
  that activity with independently performed formal design or review.
- Review each TLA+ property, protocol/fault transition and fairness assumption.
- Confirm licensing, all reference metadata, and privacy of logs/source.
- Run the full TLC-dependent pytest suite and CI from a clean checkout.
- Review separate later FACS v3 studies before making claims about them.
- Publish initially as a private repository; after owner review, change
  visibility to public and then share the verified repository URL.

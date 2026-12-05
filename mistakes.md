# Mistake log

## 5 December 2026 — repository cleanup review

- A local code excerpt displayed a hard-coded public player name during the publication review. The name was in the script rather than a newly opened data row. The shared audit script omits the identifying fixtures, and the original frozen script was preserved. The worksheet and identifying outputs were excluded from the reviewed GitHub snapshot.
- A staged whitespace check treated the generated Windows CRLF line endings as whitespace and printed more diagnostics than needed. Checking with Git's CRLF-aware whitespace setting passed without changing the generated report bytes. The local evaluation-integrity check still passed.

## 4 December 2026 — source-assessment checksum scope and public preview

- The first integrity check assumed every receipt path appeared in the handover baseline. Its scope guard stopped before computing results. Comparing metadata paths showed that the v2 public question pack was separately hashed. The corrected checker explicitly allows those four non-worksheet paths and checks the v1 generator digest as well. The original freeze receipts and baseline were not edited.
- A broad web result for the salimt publisher dictionary included part of a public example preview. No local identifying records were sent to the publisher or printed. Subsequent research used repository metadata or filtered lines, and the assessment includes no player examples.

## 23 November 2026 — source disagreement in extra career verification

Official-looking sources disagreed on a candidate's exact birthday: a club history and two other sources list different exact dates in 1979. The local source is not overwritten. All reviewed sources agree on 1979, so the requested decade condition can be corroborated, with exact-day conflict disclosed in local answers. The oversized UEFA PDF was not directly readable; indexed contents are explicitly labeled. An inaccessible club profile/video was replaced as participation proof by a readable official league match account. A player-name domain checked during discovery disclosed it was fan-run and was not treated as an official player source. Regenerated affected club reviews/reports and tested the nation extension separately.

## 23 November 2026 — 36-club scope preparation

The initial metadata-only shortlist check used an incorrect club ID for Napoli. The lookup returned no matching profile, so the 36-club/league validation failed before import. Corrected the explicit mapping and reran all 36 identity/competition checks successfully in src/13_prepare_club_scope.py. No raw file or player record was changed. The selected-36 import/reports use a separate prefix so the nine-club baseline is not overwritten.

## 23 November 2026 — expanded historical pilot

Initial external-case matching assumed a display name was unique. Two profiles shared one public name; the review test correctly refused to attach evidence. Changed matching to exact normalized name AND externally checked full birth date, requiring one unique source record and all requested positive competitive memberships. No people or raw rows were merged. The initial run reported 169/171 checks; regenerated results record the corrected checks and explicit source-gap outcome.

Another externally documented positive case had no matching source profile. This is a data-coverage failure, not a reason to manufacture an identity or replace the source answer with career memory. Public evidence is saved in the local reviewer worksheet; the query correctly returns no supported answer for that missing case. Tests now distinguish available matched cases from this known unresolved coverage case, and the aggregate report states both. Passing implementation tests does not mean all real-world positives were recovered.

A preliminary PowerShell python -c diagnostic failed because of nested quoting before accessing records. Moved the diagnostic to a local work script; no inputs/results were altered by that failed command. The historical endpoint also now includes limit in its query fingerprint so a limited page cannot overwrite a full answer under the same filename; explicit truncation and distinct paths are tested.

## 19 November 2026: audit-script syntax caught before record processing

- What went wrong: two Markdown report list comprehensions were missing closing square brackets in the first draft of `src/01_validate_inputs.py`.
- How detected: `python -m py_compile` failed before the audit was run.
- Effect: no dataset records were processed by the failed version and no audit findings were produced.
- Correction: repaired the list delimiters.
- Verification: compilation passed, then a synthetic end-to-end audit fixture passed checks for exact duplicates, join fan-out, unmatched and blank keys, invalid dates, all-table coverage and raw checksum preservation. The real audit used the corrected script.

## 19 November 2026: PDF extraction environment assumptions

- What went wrong: the first brief-reading command assumed PyMuPDF was installed; it was not. A subsequent pypdf extraction encountered the shell's legacy output encoding.
- How detected: `ModuleNotFoundError`, followed by `UnicodeEncodeError`; neither was treated as a successful brief read.
- Correction: used the bundled pypdf library with Python UTF-8 mode and read all five pages successfully.
- Effect: no dataset records were involved. Requirement conclusions were made only after successful full extraction.

## 19 November 2026: unsupported historical verification fixture

- What went wrong: one proposed two-club verification fixture lacked the required appearance evidence in this snapshot.
- How detected: the generator explicitly returned an unresolved fixture rather than inventing the missing membership; the report-completeness check caught that this did not provide three concrete checks.
- Correction: selected a different fixed example supported by local appearance records. The change is to an audit illustration, not a held-out benchmark or the research hypothesis.
- Verification: all three generated checks now have local dataset evidence and pending independent human verdicts. No claim is marked independently verified. This illustrates why older transfer history cannot establish older appearance coverage.

For each mistake, record:

## 19 November 2026: Windows read-only SQLite URI

- What went wrong: the initial index builder attached a `file:` URI using a connection without URI mode enabled. SQLite could not open the source database.
- How detected: the build failed before reading source rows or producing eligibility results.
- Correction: enabled URI mode and constructed the Windows source URI with Path.as_uri(). Retained the failed empty database under work/ for inspection.
- Verification: the corrected build attached the audited database read-only and completed its counted stages.

## 19 November 2026: reserve-name heuristic false positives

- What went wrong: a conservative name flag treated Willem II and B SAD as possible reserve teams because of "II" and "B" in their names.
- How detected: the generated review-flags file listed both entities; checking the club's own history and a Portuguese federation decision showed first-team identities.
- Correction: added sourced ID-specific first-team overrides; preserve distinct club IDs rather than merging entities. Rebuild the index so neither is incorrectly omitted.
- Implication: a name regex is a review aid, not a reliable team-level classifier. Add regression cases for both names as well as actual reserve entities.

For future mistakes, record:

## 19 November 2026: historical source paths and Git LFS

- What went wrong: the supplementary dataset README's raw/ paths did not match its actual tree, and the performance file's Git blob was a small LFS pointer rather than CSV content.
- How detected: documented paths returned 404; the pinned GitHub tree and file signature exposed the actual paths and LFS metadata.
- Correction: resolve the actual paths at a pinned revision, download through the publisher's media endpoint, and check the declared SHA-256 and byte length before parsing. Never import the pointer as a dataset.
- Verification: both source snapshots were acquired and checked; the original archive remained unchanged.

## 19 November 2026: cross-source birth-date formats

- What went wrong: a date-only parser did not recognize timestamp-formatted birth dates in the original archive and incorrectly flagged an identity reconciliation conflict.
- How detected: the crosswalk gate stopped the comparison. Aggregate diagnostics showed agreeing names and birth-year prefixes, with timestamps only in the original source.
- Correction: parse the original ISO timestamp explicitly before comparing birth years; do not guess identity from name alone or bypass the conflict gate.
- Verification: added a timestamp-format regression check and reran the historical trial before reporting its comparison.

## 19 November 2026: SQLite connection cleanup on Windows

- What went wrong: a SQLite transaction context was treated as if it also closed the connection. A synthetic stale-policy test left an open handle, preventing temporary fixture cleanup on Windows.
- How detected: the complete test runner failed with a Windows file-in-use error, so no passing evaluation was reported.
- Correction: use contextlib.closing for read-only tool/evaluation connections. Keep fixture cleanup targets explicitly inside work/.
- Verification: the next run completed fixture cleanup and proceeded to real-data comparisons.

## 19 November 2026: missing common club alias

- What went wrong: "Willem II" did not exactly match the source display name "Willem II Tilburg". The resolver correctly refused a guessed partial match, but the expected common alias was missing.
- How detected: the synthetic empty-intersection test returned QueryError; the first pilot reported 34/35 functional checks rather than calling it a pass.
- Correction: added an explicit reviewed ID-specific alias and its own regression check. Do not broadly strip location names from all clubs.
- Verification: the corrected pilot passed all 36 functional checks and all five real-data reference comparisons. Generated results/tool_functional_tests.csv and results/tool_reference_checks.csv record the evidence. This is software agreement, not blind model accuracy.

- Date:
- What went wrong:
- How it was detected:
- Affected data, code, or results:
- Correction:
- Verification and regenerated outputs:

## 2026-11-19 — notebook annotation environment check
What went wrong: The initial notebook-inspection command assumed `python` was available on PATH.
Detection: PowerShell reported that `python` was not recognized.
Affected: Only the inspection command; no notebook or generated output was changed.
Correction: Used PowerShell JSON parsing for inspection and will use the available Node.js runtime for deterministic notebook generation and validation.

## 2026-11-19 — historical trial acquisition and review

The supplementary repository README referenced obsolete paths. The actual repository tree identified datalake paths; the performance download was a Git LFS pointer, not CSV data. Resolved the pinned LFS object and checked its advertised size and SHA-256 before import. Original raw files were unaffected.

An external review fixture was initially selected from career memory and did not match the third actual source candidate. The unique-identity/birth test failed rather than attaching evidence to the wrong person. Corrected the fixture only after an exact local source identity/birth match and independent public-source checks. The absent externally known case remains a coverage limitation, not an invented imported player. Initial 26/27 checks were superseded by regenerated 27/27 checks and answer reports.

Original-source birth dates included timestamps; the first crosswalk parser expected date-only strings, causing false conflicts. Added ISO timestamp parsing and a regression test; rechecked source IDs, names and birth years locally. All actual matched identities agree, and one candidate is absent from the original profiles. No raw values were edited.
# Coverage v2 preservation inventory — 23 November 2026

The first build used an overly broad outputs/answers file glob for checksum preservation. That could hash human grader/worksheet bytes although their contents were not displayed, interpreted or used as references. Code inspection exposed the scope error. Restricted the inventory to the eight explicitly known original evaluation JSON/Markdown files, rebuilt the manifest/report, and reran the tests. No human labels influenced evidence or tests, no human files were edited, and no identifying content was printed. Future preservation inventories must use explicit original-answer allowlists rather than scanning the mixed human/agent answer directory.


### PP-B02 Python launch

The documented Python path was unavailable and the fallback command was missing from PATH. The first launch exited before querying the index or generating evidence. Retried successfully with the installed bundled Python 3.12.16. No earlier result needed regeneration.

# Mistake log

| What went wrong | How it was found | What it affected | Correction |
| --- | --- | --- | --- |
| The initial audit script had a syntax error. | A compile check failed before record processing. | The audit could not start. | Fixed the syntax and reran validation before processing the archive. |
| The first reserve-team name rule flagged senior clubs. | Reviewing flagged clubs showed that some suffixes belonged to first-team names. | Eligible clubs could be wrongly excluded. | Added documented club-specific overrides. Unresolved teams remain excluded. |
| The initial SQLite read-only path was invalid on Windows. | The connection failed in a local test. | A script could not attach the audit database. | Used an absolute file URI with `mode=ro` and checked the recovery. |
| One source-supported claim was initially too strong. | The source listed a bench role, but the absence of an appearance row left participation unresolved. | The evidence could not establish whether the player entered. | Kept the case unresolved and required an independent lineup and substitution record for verification. |

The detailed local log includes further development issues and private evaluation material. This log records the issues relevant to the shared modern analysis workflow.

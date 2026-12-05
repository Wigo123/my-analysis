# Analysis plan

## Question

Which football players cover the greatest number of unordered club pairs within a selected group, based on qualifying career appearances? A separate verification question asks how reliably the research agent answers club-career requests against independently checked evidence.

## Theory

Players with more varied observed careers overall may cover more selected-club pairs. For a player with `k` qualifying clubs inside the selected group, the number of covered pairs is exactly `k(k−1)/2`. To test the theory empirically, compare pair coverage with the number of distinct qualifying clubs across the broader observed career. A weak, null, or negative association would count against the theory. Coverage gaps and differences in career length limit interpretation.

## Data and scope

- The source is Football Data from Transfermarkt. Keep the original ZIP in `data/raw/archive.zip`. The [data dictionary](data/README.md) records its checksum, row grain, columns, and observed limits.
- The modern tool uses records from 2012-07-03 through 2026-06-28 inclusive. The club universe is based on observed first-tier participation in England, Spain, Germany, Italy, France, Portugal, and the Netherlands. Set the selected group before running the ranking.
- Require a positive-minute senior competitive appearance for the match-time club. Loan appearances count for the receiving club. Transfer records, registrations, unused bench listings, and reserve or youth teams do not establish eligibility. Log unresolved teams, appearances, and joins.

## Planned test

1. Validate inputs and build the observed player–club eligibility index. Save row counts and reasons for each filter and join.
2. Count selected-group memberships and covered pairs. Rank by pair count, preserve ties, and include zero-coverage players in the descriptive comparison if they have any eligible selected-group club. Report coverage as a fraction of all possible pairs when the group has at least two clubs.
3. Use a separate extraction under the same evidence rules for broader career variety, including clubs outside the selected group. Plot pair coverage against broader career variety and report the Spearman rank correlation if both vary. Check sensitivity to unresolved records and coverage differences. Treat the results as descriptive.
4. Recompute the headline result independently and check participation evidence by hand. Compare a supervised run with an autonomous run, log discretionary choices and errors, and repeat the same question in a fresh context. Keep evaluation references separate from the answering agent. Record the model and version when visible.

## Output map and status

| Stage | Producer | Outputs |
| --- | --- | --- |
| Input audit | `src/01_validate_inputs.py` | Data dictionary in `data/README.md`, audit tables in `results/`, local audit database and manifest in `data/derived/` |
| Eligibility index | `src/02_build_eligibility.py` | `results/eligibility_build.csv`, `results/eligibility_summary.md`, local index and provenance in `data/derived/` |
| Club intersection | `src/03_club_intersection.py` | Local answer files in `outputs/answers/`, aggregate run metadata in `data/derived/` |
| Main analysis and independent verification | Pending | Ranking, comparison, and verification outputs will be linked after their scripts and checks are complete |

Use the [run instructions](README.md) from the project root. The audit uses seed `20261119` for sampling. The main ranking, career-variety comparison, and independent headline recomputation remain pending. The historical club and senior national-team evaluations are separate local development work with frozen versions.

## Plan changes

The audit established the modern evidence window and identified missing appearances and unresolved joins before deciding eligibility rules. The GitHub layout was prepared on 5 December 2026 around the original dataset and assignment workflow. The separate historical and national-team development work is preserved locally.

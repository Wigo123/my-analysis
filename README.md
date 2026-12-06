# Possession Play analysis

Which football players can answer the greatest number of club pairs in a chosen group? The project uses actual senior competitive club appearances to establish pair eligibility and records how the analysis and the agent's answers are checked.

| Location | Purpose |
| --- | --- |
| [analysis.md](analysis.md) | Final analysis, verification, and conclusion |
| [reflection.md](reflection.md) | Mistakes, corrections, and lessons |
| [AGENTS.md](AGENTS.md) | Standing instructions and verification rules |
| [plan.md](plan.md) | Research question, theory, planned test, and output map |
| [data/README.md](data/README.md) | Source, column definitions, and audit limits |
| `data/raw/` | Place the unchanged source ZIP here |
| `data/derived/` | Intermediate datasets, indexes, and provenance |
| [src/](src/) | Numbered Python scripts in execution order |
| [results/](results/) | Generated aggregate tables and summaries |
| [mistakes.md](mistakes.md) | Error log and corrections |

## Run locally

Start with the [full setup instructions](RUNNING.md#full-setup-from-a-fresh-clone).
The setup installs the modern, historical, and senior-national-team routes
from the pinned release assets and publisher sources. It includes an aggregate
verification command. The run instructions also describe the shorter modern-only setup.

The [input audit](results/audit_summary.md), [eligibility build](results/eligibility_summary.md), and [club-pair analysis](results/club_combination_analysis.md) are complete. See [running the final analysis](RUNNING.md) for reproduction commands and [blind evaluation results](results/blind-evaluation-results.md) for the frozen agent pilot.

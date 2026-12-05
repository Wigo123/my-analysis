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

Use Python 3.12 from the repository root. Obtain the project’s Football Data from Transfermarkt input separately, place it at `data/raw/archive.zip`, and compare its SHA-256 with the value in the data dictionary. Keep the source archive, generated databases, and per-player answers local.

```powershell
python -m pip install -r requirements.txt
python src/01_validate_inputs.py
python src/02_build_eligibility.py
python src/03_club_intersection.py --clubs Chelsea "Manchester City"
```

The modern query uses the inclusive 2012-07-03 to 2026-06-28 evidence window and the competition and club rules in `eligibility_policy.json`. It reports aggregate counts in the terminal and saves identifying evidence in local `outputs/answers/` files. The audit and query scripts make zero model calls. The shared audit script omits the identifying fixtures retained in the local development copy.

The [input audit](results/audit_summary.md), [eligibility build](results/eligibility_summary.md), and [club-pair analysis](results/club_combination_analysis.md) are complete. See [running the final analysis](RUNNING.md) for reproduction commands and [blind evaluation results](results/blind-evaluation-results.md) for the frozen agent pilot.

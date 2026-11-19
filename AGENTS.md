# Standing instructions

- Before analysis, write the question, theory, and planned test in plan.md. Record later changes and why they were needed.
- Preserve data/raw exactly as supplied. Never edit, overwrite, or delete raw inputs.
- Write all generated intermediate datasets to data/derived.
- Keep analysis code in src, numbered in execution order (for example, 01_validate.py, 02_transform.py, 03_analyze.py).
- Use relative paths from this project root. Document dependencies, commands, assumptions, and random seeds so the analysis can be reproduced.
- Validate inputs and report missing values, duplicates, exclusions, and unexpected values before interpreting results.
- Save every output table and figure in results. Each output must be produced by one identified script; do not manually edit generated outputs.
- Separate planned tests from exploratory analysis. Report uncertainty and limitations, including findings that do not support the theory.
- Record errors in mistakes.md: what went wrong, how it was detected, what was affected, and how it was corrected. Regenerate affected outputs after a correction.
- Never invent data or results. If required inputs are missing, state what is missing.

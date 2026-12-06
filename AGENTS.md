# Standing instructions

- Follow `plan.md`. Ask before changing the planned analysis and log discretionary choices.
- Read `data/README.md` for the audited schema and coverage limits. Never modify `data/raw/`. Write generated datasets under `data/derived/`.
- Use numbered scripts in `src/`, relative paths from the project root, and fixed random seeds where applicable. Document dependencies and run commands.
- Report row counts and reasons after every filter, merge, or drop. Check missingness, duplicates, excluded rows, and unexpected values before interpreting results.
- Save each analysis table and figure in `results/` and identify its producer. Trace write-up numbers to generated outputs.
- Keep identifying records, answer files, grader materials, and credentials local. Log model calls, model versions when visible, and shareable prompts and outputs without exposing identifying data.
- Separate planned and exploratory analysis. State uncertainty and unsupported claims. Do not infer causation from a descriptive comparison.
- Record mistakes, how they were detected, what they affected, and how they were corrected in `mistakes.md`.
- For a football career query, interpret the question and use `src/24_ask_career_v2.py`. If required inputs are absent, explain the setup in `RUNNING.md`. Use only aggregate counts in chat and ask for clarification when club, nation, or date meaning is ambiguous.

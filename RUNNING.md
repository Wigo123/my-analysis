# Reproduce the final analysis

Run from the repository root with Python 3.12. Obtain the data archive separately,
verify its hash against the data dictionary, and place it in data/raw/archive.zip.

```powershell
python -m pip install -r requirements.txt
python -X utf8 src/01_validate_inputs.py
python -X utf8 src/02_build_eligibility.py
python -X utf8 src/31_analyze_club_combinations.py
```

The final script uses the locally built SQLite index, the club-season coverage
audit, and the checked-in policies. It runs deterministically with no network
access or model calls. Aggregate tables and the plot are in results/. Local
rankings and match evidence are written to results/local/.

The blind pilot was run separately with the frozen v2 system in the local
project. The checked-in evaluation materials provide the run prompts and
aggregate findings. Original answers and the grading key stay with the
local evaluation record.

# Run Possession Play

## Get the data

Download the exact study inputs from the [GitHub release](https://github.com/Wigo123/my-analysis/releases/tag/poss-play-reproduction-v1).
Put `archive.zip` at `data/raw/archive.zip`. For the quickest setup, extract
`modern-index.zip` into the repository root so its files land under `data/derived/`.
The release lists the SHA-256 checksums for both downloads.

## Run a modern club-pair query

From the repository root with Python 3.12:

```powershell
python -m pip install -r requirements.txt
python -X utf8 src/24_ask_career_v2.py --clubs Arsenal Barcelona
```

In Codex, open the repository folder and ask which players made eligible
senior competitive appearances for Arsenal and Barcelona in the frozen window.
The same endpoint delegates modern questions to `src/03_club_intersection.py`.
The Arsenal–Barcelona example returns seven observed players on this snapshot.
The CLI keeps individual answer evidence in the ignored `outputs/answers/` folder.

## Rebuild or rerun the analysis

Run the first two commands below if you want to rebuild the index from the
raw archive. If you extracted the prepared index, you can run the final
analysis command directly with the raw archive in place.

```powershell
python -X utf8 src/01_validate_inputs.py
python -X utf8 src/02_build_eligibility.py
python -X utf8 src/31_analyze_club_combinations.py
```

The final script uses the locally built SQLite index, the club-season coverage
audit, and the checked-in policies. It runs deterministically with no network
access or model calls. Aggregate tables and the plot are in `results/`.
Local rankings and match evidence are written to `results/local/`.

## Historical routes and blind pilot

The v2 endpoint source is included. Historical birth-cohort and senior-national-team
queries need the original project's separate reviewed catalog and indexes. Those
inputs depend in part on a supplementary archive with unconfirmed redistribution
terms. The release runs the modern route. The
[blind evaluation summary](results/blind-evaluation-results.md) records all six
first-response results from the full local v2 setup.

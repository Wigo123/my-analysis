# Run Possession Play

## Full setup from a fresh clone

Use Python 3.12 and sign in to [GitHub CLI](https://cli.github.com/) with an
account that has access to this private repository. From the repository root:

```powershell
python -m pip install -r requirements.txt
python -X utf8 src/32_setup_reproduction.py
python -X utf8 src/33_verify_reproduction.py
```

The setup downloads three checksum-pinned assets from the
[GitHub release](https://github.com/Wigo123/my-analysis/releases/tag/poss-play-reproduction-v1):
the original modern archive, the prepared modern index, and the reviewed v2
evidence. It fetches the two historical CSVs directly from the original
publisher at a fixed commit, then rebuilds the historical and senior-national-team
SQLite indexes locally. The initial import needs several gigabytes of free
disk space and may take a few minutes. The resulting runtime files are Git-ignored.

If GitHub CLI is unavailable, download `archive.zip`, `modern-index.zip`, and
`reviewed-v2-evidence.zip` from the release into one folder and run
`python -X utf8 src/32_setup_reproduction.py --downloads PATH_TO_FOLDER`.
The Python setup still needs internet access to fetch the pinned historical
CSV files. The reviewed records and input snapshots match the study, while
locally rebuilt database bytes and query IDs can differ by environment.

## Get only the modern data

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

After the full setup, try these reviewed queries:

```powershell
python -X utf8 src/24_ask_career_v2.py --clubs Liverpool Chelsea --birth-year-from 1970 --birth-year-to 1979
python -X utf8 src/24_ask_career_v2.py --clubs "Manchester United" --nation Argentina
```

For the original Codex workflow, open this checkout in Codex and ask a career
question in plain English. Tell Codex to use the v2 endpoint and report the
tool's aggregate counts and coverage. The deterministic backend also works
directly through the Python commands above.

The [six pilot prompts](results/blind-evaluation-runner.md) can be run in fresh
Codex chats against the installed endpoint. The verification script checks the
four factual case counts and the endpoint's rejection of the ambiguous national
team label. The actual clarification and date-limitation responses belong to
the Codex workflow. The [original pilot summary](results/blind-evaluation-results.md)
records those first responses. The private grading key and original answer files
are separate from the runnable project.

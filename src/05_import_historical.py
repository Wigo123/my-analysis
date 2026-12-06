"""Download pinned supplementary source files, audit locally, import trial data.

Print headers and aggregate metrics only. Never print source player records.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import json
import platform
import sqlite3
import urllib.request
import zipfile
from pathlib import Path

import pandas as pd

ROOT=Path(__file__).resolve().parents[1]
REVISION="da9227e1f42baf74561324290dbf1ad2e3c00edd"
REPO="salimt/football-datasets"
MAX_BYTES=700*1024*1024
PATHS={
    "profiles":"datalake/transfermarkt/player_profiles/player_profiles.csv",
    "performances":"datalake/transfermarkt/player_performances/player_performances.csv",
}


def sha(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(1048576),b""):h.update(block)
    return h.hexdigest()


def download(url,path,limit=MAX_BYTES):
    request=urllib.request.Request(url,headers={"User-Agent":"PossessionPlayAcademicResearch/0.1"})
    total=0
    with urllib.request.urlopen(request,timeout=60) as response,path.open("xb") as f:
        if response.headers.get("Content-Length") and int(response.headers["Content-Length"])>limit:
            raise RuntimeError("Source exceeds bounded trial download size")
        for block in iter(lambda:response.read(1048576),b""):
            total+=len(block)
            if total>limit:raise RuntimeError("Source exceeds bounded trial download size")
            f.write(block)
    return total


def acquire(root=ROOT):
    raw=root/"data/raw/historical"/REVISION
    raw.mkdir(parents=True,exist_ok=True)
    work=root/"work/historical_downloads"
    work.mkdir(parents=True,exist_ok=True)
    files=[]
    previous_path=root/"data/derived/historical_source_manifest.json"
    previous=json.loads(previous_path.read_text(encoding="utf-8")) if previous_path.exists() else {}
    previous_files={f["kind"]:f for f in previous.get("files",[])}
    for kind,relative in PATHS.items():
        target=raw/Path(relative).name
        metadata={"kind":kind,"repo":REPO,"revision":REVISION,"source_path":relative,
                  "retrieved_date":"2026-11-19","reuse_status":"No dataset redistribution license established; local academic trial only"}
        original_url=f"https://raw.githubusercontent.com/{REPO}/{REVISION}/{relative}"
        pointer=work/(kind+"_source_download")
        if not target.exists():
            if pointer.exists():raise RuntimeError("Incomplete/staged download exists; inspect before retrying")
            download(original_url,pointer)
            with pointer.open("rb") as f:prefix=f.read(512)
            if prefix.startswith(b"version https://git-lfs.github.com/spec/v1"):
                fields=dict(line.split(" ",1) for line in prefix.decode().splitlines() if " " in line)
                expected=int(fields["size"])
                expected_sha=fields["oid"].split(":",1)[1]
                if expected>MAX_BYTES:raise RuntimeError("LFS object exceeds trial size limit")
                data=work/(kind+"_lfs_data")
                if data.exists():raise RuntimeError("Incomplete LFS download exists; inspect before retrying")
                media=f"https://media.githubusercontent.com/media/{REPO}/{REVISION}/{relative}"
                download(media,data,expected)
                if data.stat().st_size!=expected or sha(data)!=expected_sha:
                    raise RuntimeError("LFS size/hash mismatch; do not import")
                data.replace(target)
                metadata.update(lfs=True,lfs_sha256=expected_sha,lfs_bytes=expected,download_url=media)
            else:
                pointer.replace(target)
                metadata.update(lfs=False,download_url=original_url)
        else:
            # A rerun reads existing immutable snapshots, never overwrites them.
            known=previous_files.get(kind)
            if not known or known["sha256"]!=sha(target):
                raise RuntimeError("Cached raw snapshot lacks matching recorded provenance")
            metadata=dict(known)
            metadata.update(cached=True)
        metadata.update(local_path=str(target.relative_to(root)),bytes=target.stat().st_size,sha256=sha(target))
        files.append(metadata)
        print(json.dumps({"kind":kind,"bytes":metadata["bytes"],"sha256":metadata["sha256"],"revision":REVISION}),flush=True)
    return files


def parse_birth(value):
    value=str(value).strip()
    if not value:return None,None,"missing"
    for pattern in ["%Y-%m-%d","%d.%m.%Y","%d/%m/%Y"]:
        try:
            parsed=dt.datetime.strptime(value,pattern).date()
            if 1800<=parsed.year<=2026:return parsed.year,parsed.isoformat(),"day"
        except ValueError:pass
    if len(value)==4 and value.isdigit() and 1800<=int(value)<=2026:
        return int(value),value,"year"
    return None,None,"unresolved_format"


def integer_count(value):
    value=str(value).strip()
    return int(value) if value.isdigit() else None


def import_trial(files,original_hash):
    """Audit both files; only retain performance rows for the two trial clubs."""
    derived=ROOT/"data/derived";results=ROOT/"results"
    pending=ROOT/"work/historical_trial_pending.sqlite"
    if pending.exists():raise RuntimeError("Pending historical index exists; inspect before retrying")
    db=sqlite3.connect(pending)
    db.execute("PRAGMA journal_mode=OFF");db.execute("PRAGMA synchronous=OFF")
    missing=[];summaries=[];headers={}
    for file in files:
        kind=file["kind"];path=ROOT/file["local_path"]
        total=0;retained=0;nulls={};types={};input_columns=[]
        for chunk in pd.read_csv(path,dtype=str,keep_default_na=False,na_filter=False,chunksize=50000):
            if not input_columns:
                input_columns=list(chunk.columns);headers[kind]=input_columns
                nulls={c:0 for c in input_columns}
            for c in input_columns:nulls[c]+=int(chunk[c].str.strip().eq("").sum())
            chunk["_row_hash"]=pd.util.hash_pandas_object(chunk,index=False).astype(str)
            chunk["_source_row"]=range(total+2,total+len(chunk)+2)
            total+=len(chunk)
            if kind=="performances":
                chunk=chunk[chunk.team_id.isin(["631","281"])].copy()
            if kind=="profiles":
                births=[parse_birth(v) for v in chunk.date_of_birth]
                chunk["birth_year"]=[v[0] for v in births]
                chunk["birth_value"]=[v[1] for v in births]
                chunk["birth_precision"]=[v[2] for v in births]
            else:
                chunk["on_pitch_count"]=[integer_count(v) for v in chunk.nb_on_pitch]
                chunk["in_group_count"]=[integer_count(v) for v in chunk.nb_in_group]
            retained+=len(chunk)
            # Create the table even if the initial input chunk contains no trial clubs.
            chunk.to_sql(kind,db,if_exists="append",index=False,chunksize=2000)
        db.execute(f'CREATE INDEX {kind}_player ON {kind}(player_id)')
        db.commit()
        rawcols=",".join('"'+c.replace('"','""')+'"' for c in input_columns)
        duplicates=db.execute(f'''SELECT COALESCE(SUM(n-1),0) FROM
            (SELECT COUNT(*) n FROM {kind} WHERE _row_hash IN
            (SELECT _row_hash FROM {kind} GROUP BY _row_hash HAVING COUNT(*)>1)
            GROUP BY {rawcols} HAVING COUNT(*)>1)''').fetchone()[0]
        summary={"kind":kind,"source_rows":total,"retained_rows":retained,"source_columns":len(input_columns),
                 "retained_exact_duplicate_excess":duplicates,"duplicate_scope":"all profiles" if kind=="profiles" else "two-club retained subset only"}
        summaries.append(summary)
        missing += [{"kind":kind,"column":c,"source_rows":total,"missing_rows":n,"missing_pct":n*100/total} for c,n in nulls.items()]
        print(json.dumps(summary),flush=True)
    db.execute("CREATE INDEX performances_team ON performances(team_id,player_id)")
    profile_dupes=db.execute("SELECT COUNT(*) FROM (SELECT player_id FROM profiles GROUP BY player_id HAVING COUNT(*)>1)").fetchone()[0]
    db.execute('''CREATE TABLE profile_states AS SELECT player_id,COUNT(*) profile_rows,
        MIN(birth_year) min_birth_year,MAX(birth_year) max_birth_year,
        CASE WHEN COUNT(*)=1 AND MIN(birth_year) IS NOT NULL THEN 'usable_unique_profile'
        ELSE 'unresolved_identity_or_birth' END status FROM profiles GROUP BY player_id''')
    db.execute("CREATE UNIQUE INDEX profile_states_pk ON profile_states(player_id)")
    # Known source competitions establish senior league participation conservatively.
    # Other competition rows remain candidates until mapped/reviewed, never silently promoted.
    db.execute('''CREATE TABLE season_evidence AS SELECT f.*,p.birth_year,p.birth_value,p.birth_precision,p.player_name,
        CASE WHEN f.competition_id='GB1' AND f.on_pitch_count>0 AND s.status='usable_unique_profile'
        THEN 'dataset_supported_senior_league' ELSE 'candidate_or_unresolved' END eligibility_status
        FROM performances f LEFT JOIN profile_states s USING(player_id)
        LEFT JOIN profiles p ON p.player_id=f.player_id AND s.profile_rows=1''')
    db.execute("CREATE INDEX season_evidence_search ON season_evidence(team_id,player_id,birth_year)")
    orphan=db.execute("SELECT COUNT(*) FROM performances f WHERE NOT EXISTS (SELECT 1 FROM profiles p WHERE p.player_id=f.player_id)").fetchone()[0]
    supported=db.execute("SELECT COUNT(*) FROM season_evidence WHERE eligibility_status='dataset_supported_senior_league'").fetchone()[0]
    births=db.execute("SELECT birth_precision,COUNT(*) FROM profiles GROUP BY birth_precision").fetchall()
    birthrange=db.execute("SELECT MIN(birth_year),MAX(birth_year) FROM profiles WHERE birth_year IS NOT NULL").fetchone()
    cohort=db.execute("SELECT COUNT(*) FROM profiles WHERE birth_year BETWEEN 1970 AND 1979").fetchone()[0]
    unknown_counts=db.execute("SELECT COUNT(*) FROM performances WHERE on_pitch_count IS NULL").fetchone()[0]
    natural_dupes=db.execute("SELECT COUNT(*) FROM (SELECT player_id,team_id,competition_id,season_name FROM performances GROUP BY player_id,team_id,competition_id,season_name HAVING COUNT(*)>1)").fetchone()[0]
    aggregate={"profile_duplicate_id_groups":profile_dupes,"trial_performances_without_profile":orphan,
               "birth_year_min":birthrange[0],"birth_year_max":birthrange[1],"profiles_born_1970_1979":cohort,
               "birth_precision_counts":dict(births),"trial_unknown_on_pitch_rows":unknown_counts,
               "trial_positive_premier_league_rows":supported,"trial_duplicate_natural_key_groups":natural_dupes,
               "classification":"GB1 positive on-pitch totals only; other competitions are unresolved candidates",
               "identity":"Source Transfermarkt IDs within pinned supplementary source; local source reconciliation is separate",
               "season_dates":"season_name retained verbatim; no match dates or two-digit century invented"}
    print(f"Historical eligibility: {summaries[1]['retained_rows']:,} retained performance rows -> {supported:,} supported Premier League season rows; other rows remain candidates",flush=True)
    with (results/"historical_import_audit.csv").open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(summaries[0]));w.writeheader();w.writerows(summaries)
    with (results/"historical_missingness.csv").open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(missing[0]));w.writeheader();w.writerows(missing)
    for name,sql in {
        "historical_trial_competitions.csv":"SELECT competition_id,competition_name,COUNT(*) retained_rows,SUM(CASE WHEN on_pitch_count>0 THEN 1 ELSE 0 END) positive_on_pitch_rows FROM performances GROUP BY competition_id,competition_name ORDER BY competition_id",
        "historical_trial_seasons.csv":"SELECT season_name,team_id,COUNT(*) performance_rows,SUM(CASE WHEN on_pitch_count>0 THEN 1 ELSE 0 END) positive_on_pitch_rows FROM performances GROUP BY season_name,team_id ORDER BY season_name,team_id",
    }.items():
        pd.read_sql_query(sql,db).to_csv(results/name,index=False)
    manifest={"revision":REVISION,"source_files":files,"tables":summaries,"headers":headers,"audit":aggregate,
              "trial_club_ids":["631","281"],"trial_club_names":["Chelsea FC","Manchester City"],
              "original_archive_sha256":original_hash,"import_script_sha256":sha(Path(__file__)),
              "policy_version":"historical-trial-v1","model_calls":0,
              "reuse_status":"No dataset redistribution license established; local trial, no republishing of imported rows"}
    db.execute("CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT)")
    db.execute("INSERT INTO metadata VALUES('manifest',?)",(json.dumps(manifest),))
    db.commit();db.close()
    pending.replace(derived/"historical_trial.sqlite")
    (derived/"historical_import_manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    lines=["# Historical supplementary-source audit", "", "Generated by src/05_import_historical.py. Local bounded trial, not a complete all-seven-league import.","",
           "Pinned revision: `"+REVISION+"`. Profiles were retained for birth/identity lookup; performance records were scanned in full but only the two trial clubs were retained. Exact-duplicate checks for performances apply only to that retained subset.","",
           "| Table | Source rows | Retained rows | Columns | Retained exact-duplicate excess |","|---|---:|---:|---:|---:|"]
    lines += [f"| {r['kind']} | {r['source_rows']} | {r['retained_rows']} | {r['source_columns']} | {r['retained_exact_duplicate_excess']} |" for r in summaries]
    lines += ["", "Aggregate diagnostics:","", "```json",json.dumps(aggregate,indent=2),"```","",
              "`nb_in_group` is squad inclusion; it is not participation. The import treats a positive numeric `nb_on_pitch` in a known senior league as season-level participation evidence. Missing/'-' counts remain unknown. Source totals are not match dates or complete spell dates. The trial separately corroborates qualifying answer conditions against official public sources before assigning externally-verified status.","",
              "All fields' source missingness: historical_missingness.csv. Competition categories and season labels: historical_trial_competitions.csv and historical_trial_seasons.csv. Birth years are parsed conservatively with precision retained; full unparsed birth strings stay local. No day/month or season century is invented.","",
              "The source shares Transfermarkt upstream with the original archive, so agreement is not independent verification. No clear dataset redistribution license was established. Original and supplementary raw snapshots remain unchanged; identifying records stay local. The original match-evidence tool and policy have not been modified."]
    (results/"historical_source_audit.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    return aggregate


def main():
    original=ROOT/"data/raw/archive.zip"
    original_hash=sha(original)
    files=acquire()
    manifest={"revision":REVISION,"files":files,"original_archive_sha256":original_hash,
              "python":platform.python_version(),"model_calls":0,"source_independence":"Same Transfermarkt upstream; not independent fact verification"}
    derived=ROOT/"data/derived"
    (derived/"historical_source_manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    for item in files:
        path=ROOT/item["local_path"]
        with path.open(encoding="utf-8-sig",newline="") as f:
            header=next(csv.reader(f))
        print(json.dumps({"kind":item["kind"],"columns":header}),flush=True)
    aggregate=import_trial(files,original_hash)
    for item in files:
        if sha(ROOT/item["local_path"])!=item["sha256"]:raise RuntimeError("Supplementary raw snapshot changed during import")
    if sha(original)!=original_hash:raise RuntimeError("Original archive changed")
    print(json.dumps({"status":"imported","aggregate":aggregate,"all_raw_preserved":True}))


if __name__=="__main__":main()

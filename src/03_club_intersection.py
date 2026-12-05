"""Read-only career queries, local identifying answer files, aggregate stdout.

Examples:
  python src/03_club_intersection.py --clubs Chelsea 'Manchester City'
  python src/03_club_intersection.py --clubs Chelsea 'Werder Bremen' --limit 10
  python src/03_club_intersection.py --request work/request.json
"""
from __future__ import annotations

import argparse
import base64
import contextlib
import datetime as dt
import hashlib
import json
import re
import sqlite3
import sys
import time
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ALLOWED_FIELDS = {"clubs", "club_ids", "start_date", "end_date", "eligibility_policy", "dataset_sha256", "page_size", "cursor"}
LEGAL_TOKENS = {"fc", "cf", "sv", "afc", "sc", "ac", "as", "ss", "club", "de", "football"}
# Explicit reviewed public-club alias; do not generalize city-suffix removal.
EXPLICIT_ALIASES = {"willem ii": "403"}


class QueryError(ValueError):
    def __init__(self, code, message, **details):
        super().__init__(message)
        self.code, self.message, self.details = code, message, details


def normalize(value):
    value = "".join(c for c in unicodedata.normalize("NFKD", value.casefold()) if not unicodedata.combining(c))
    return " ".join(re.findall(r"[a-z0-9]+", value))


def short_name(value):
    return " ".join(t for t in normalize(value).split() if t not in LEGAL_TOKENS)


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def resolve_clubs(db, values):
    if not isinstance(values, list) or not 2 <= len(values) <= 20 or any(not isinstance(v, str) or not v.strip() or len(v)>150 for v in values):
        raise QueryError("invalid_clubs", "Provide 2 to 20 nonempty club names or club IDs.")
    rows = [dict(r) for r in db.execute("SELECT club_id,name,club_code,classification FROM clubs")]
    resolved = []
    for value in values:
        value = value.strip()
        explicit_id=EXPLICIT_ALIASES.get(normalize(value))
        by_id = [r for r in rows if r["club_id"] == value or (explicit_id is not None and r["club_id"]==explicit_id)]
        exact = by_id or [r for r in rows if normalize(value) in {normalize(r["name"]),normalize(r["club_code"]),short_name(r["name"]),short_name(r["club_code"])}]
        candidates = exact
        if not candidates:
            # Suggestions never become an automatic fuzzy match.
            suggestions = [r for r in rows if normalize(value) in normalize(r["name"]) or normalize(value) in normalize(r["club_code"])]
            code = "ambiguous_club" if len(suggestions)>1 else "unknown_club"
            raise QueryError(code, "No unique exact club match in the frozen universe. Choose an explicit candidate or club ID.",
                             input=value, candidates=[{"club_id":r["club_id"],"name":r["name"]} for r in suggestions[:10]])
        if len(candidates) != 1:
            raise QueryError("ambiguous_club", "Club alias matches multiple entities; choose a club ID.",
                             input=value,candidates=[{"club_id":r["club_id"],"name":r["name"]} for r in candidates])
        club = candidates[0]
        if club["classification"] != "confirmed_historical_first_tier_entity":
            raise QueryError("unresolved_club", "Club entity has an unresolved reserve/youth classification.",input=value)
        if club["club_id"] in {r["club_id"] for r in resolved}:
            raise QueryError("duplicate_club", "Two supplied names/IDs resolve to the same club.")
        resolved.append(club)
    return resolved


def validate_request(db, request, policy, metadata):
    if not isinstance(request, dict) or set(request)-ALLOWED_FIELDS:
        raise QueryError("unsupported_request", "Request must be an object with only the documented fields.")
    if ("clubs" in request) == ("club_ids" in request):
        raise QueryError("invalid_clubs", "Supply exactly one of clubs or club_ids.")
    clubs = resolve_clubs(db, request.get("clubs", request.get("club_ids")))
    start, end = request.get("start_date", policy["start_date"]), request.get("end_date", policy["end_date"])
    for value in [start,end]:
        try:
            if not isinstance(value,str) or len(value)!=10 or dt.date.fromisoformat(value).isoformat()!=value:
                raise ValueError()
        except (ValueError,TypeError):
            raise QueryError("invalid_dates", "Dates must be valid YYYY-MM-DD calendar dates.")
    if start>end:
        raise QueryError("invalid_dates", "Start date must not follow end date.")
    if start<policy["start_date"] or end>policy["end_date"]:
        raise QueryError("unsupported_window", "Dates extend outside the frozen evidence window.",
                         allowed_start=policy["start_date"],allowed_end=policy["end_date"])
    if request.get("eligibility_policy",policy["policy_version"]) != metadata["policy_version"]:
        raise QueryError("policy_mismatch", "Requested policy is not the index's policy.")
    if request.get("dataset_sha256",metadata["dataset_sha256"]) != metadata["dataset_sha256"]:
        raise QueryError("snapshot_mismatch", "Requested snapshot is not the indexed snapshot.")
    size = request.get("page_size",50)
    if type(size) is not int or not 1<=size<=100:
        raise QueryError("invalid_page_size", "page_size must be an integer from 1 to 100.")
    canonical = {"club_ids":sorted(c["club_id"] for c in clubs),"start_date":start,"end_date":end,
                 "policy_sha256":metadata["policy_sha256"],"dataset_sha256":metadata["dataset_sha256"],
                 "classification_sha256":metadata.get("classification_sha256"),
                 "build_script_sha256":metadata.get("build_script_sha256")}
    query_id = fingerprint(canonical)
    offset = 0
    cursor = request.get("cursor")
    if cursor is not None:
        try:
            if not isinstance(cursor,str) or len(cursor)>1024:
                raise ValueError()
            decoded = json.loads(base64.b64decode(cursor.encode(),altchars=b"-_",validate=True))
            if set(decoded)!={"offset","query_id"} or type(decoded["offset"]) is not int or decoded["offset"]<0 or decoded["query_id"]!=query_id:
                raise ValueError()
            offset = decoded["offset"]
        except (ValueError,TypeError,UnicodeError):
            raise QueryError("invalid_cursor", "Cursor is malformed or belongs to a different query/snapshot.")
    return {"clubs":clubs,"start_date":start,"end_date":end,"page_size":size,"offset":offset,"query_id":query_id}


def query_index(db, request, policy, metadata):
    args = validate_request(db,request,policy,metadata)
    ids = [c["club_id"] for c in args["clubs"]]
    marks=",".join("?" for _ in ids)
    where=f"club_id IN ({marks}) AND date>=? AND date<=?"
    params=(*ids,args["start_date"],args["end_date"])
    evidence_rows = db.execute("SELECT COUNT(*) FROM eligible_appearances WHERE "+where,params).fetchone()[0]
    membership_rows = db.execute("SELECT COUNT(*) FROM (SELECT player_id,club_id FROM eligible_appearances WHERE "+where+" GROUP BY player_id,club_id)",params).fetchone()[0]
    selected=f"SELECT player_id FROM eligible_appearances WHERE {where} GROUP BY player_id HAVING COUNT(DISTINCT club_id)=?"
    selected_params=(*params,len(ids))
    total=db.execute("SELECT COUNT(*) FROM ("+selected+")",selected_params).fetchone()[0]
    if args["offset"]>total:
        raise QueryError("invalid_cursor", "Cursor offset exceeds this query's observed result count.")
    rows=db.execute("SELECT p.player_id,p.name FROM ("+selected+") s JOIN players p USING(player_id) ORDER BY p.player_id COLLATE BINARY LIMIT ? OFFSET ?",
                    (*selected_params,args["page_size"],args["offset"])).fetchall()
    people=[]
    for row in rows:
        evidence=[]
        for club in args["clubs"]:
            found=db.execute('''SELECT e.*,c.name competition_name FROM eligible_appearances e
                JOIN competitions c USING(competition_id) WHERE e.player_id=? AND e.club_id=?
                AND e.date>=? AND e.date<=? ORDER BY e.date,e.source_row LIMIT 1''',
                (row["player_id"],club["club_id"],args["start_date"],args["end_date"])).fetchone()
            if found is None:
                raise RuntimeError("Intersection has no corresponding evidence record")
            evidence.append(dict(found))
        people.append({"player_id":row["player_id"],"name":row["name"],"evidence":evidence})
    next_cursor=None
    if args["offset"]+len(people)<total:
        next_cursor=base64.urlsafe_b64encode(json.dumps({"offset":args["offset"]+len(people),"query_id":args["query_id"]},separators=(",", ":")).encode()).decode()
    return {"status":"matched" if total else "no_observed_answer", "query_id":args["query_id"],
            "clubs":[{"club_id":c["club_id"],"name":c["name"]} for c in args["clubs"]],
            "start_date":args["start_date"],"end_date":args["end_date"],
            "policy_version":metadata["policy_version"],"dataset_sha256":metadata["dataset_sha256"],
            "total_observed_players":total,"returned_players":len(people),"offset":args["offset"],
            "next_cursor":next_cursor,"complete_page_set":next_cursor is None and args["offset"]==0,
            "trace":[{"stage":"requested_club_and_date_filter","input_rows":metadata["eligible_appearance_rows"],"output_rows":evidence_rows,"reason":"Requested clubs and inclusive dates"},
                     {"stage":"deduplicate_player_club","input_rows":evidence_rows,"output_rows":membership_rows,"reason":"Distinct memberships; repeat spells do not add clubs"},
                     {"stage":"intersection","input_rows":membership_rows,"output_rows":total,"reason":"Players with evidence for every requested club"},
                     {"stage":"pagination","input_rows":total,"output_rows":len(people),"reason":"Stable source-ID order; not a merit ranking"}],
            "warnings":["Observed snapshot answers only; absence is not proof of no historical spell.",
                        "Earlier transfers do not supply appearance evidence before the frozen window.",
                        "Unknown classifications, unresolved identities and zero-minute records are not confirmed evidence.",
                        "Player-identifying records are written locally, not returned in model-visible stdout."],
            "people":people}


def public_summary(result):
    return {k:v for k,v in result.items() if k!="people"}


def escape(value):
    return str(value).replace("|","\\|").replace("\n"," ").replace("\r"," ").replace("<","&lt;").replace(">","&gt;")


def render_answer(result, path):
    names={c["club_id"]:c["name"] for c in result["clubs"]}
    text=["# Club-intersection answer", "", "Generated by src/03_club_intersection.py. Contains identifying evidence: keep local.", "",
          "Requested clubs: "+", ".join(escape(c["name"]) for c in result["clubs"])+".",
          f"Inclusive dates: {result['start_date']} through {result['end_date']}. Policy: {result['policy_version']}.",
          f"Observed matching players: {result['total_observed_players']}. This page returns {result['returned_players']} starting at offset {result['offset']}. Order is deterministic, not a ranking.", ""]
    if not result["people"]:
        text += ["No qualifying player was found in this snapshot under these rules. This does not establish that no such player exists historically.", ""]
    for index, person in enumerate(result["people"],result["offset"]+1):
        text += [f"## {index}. {escape(person['name'])}", "", f"Local player identifier: {escape(person['player_id'])}.", ""]
        for e in person["evidence"]:
            text += [f"- {escape(names[e['club_id']])}: {e['date']}, {escape(e['competition_name'])}, recorded minutes {escape(e['minutes_played'])}. Source: appearances.csv record ordinal {e['source_row']}; game_id {e['game_id']}. [Source match record]({e['match_url']})."]
        text += ["", "Eligibility explanation: a qualifying match appearance is recorded for each requested club. Contract ownership or a transfer alone was not used.", ""]
    text += ["## Limits", ""]+["- "+w for w in result["warnings"]]
    if result["next_cursor"]:
        text += ["", "More results are available. Next cursor:", "", "```text",result["next_cursor"],"```"]
    text += ["", "Archive SHA-256: `"+result["dataset_sha256"]+"`.","Query ID: `"+result["query_id"]+"`."]
    path.write_text("\n".join(text)+"\n",encoding="utf-8")


def run(request, root=ROOT, write=True):
    root=Path(root)
    start=time.perf_counter()
    policy_path=root/"eligibility_policy.json"
    policy=json.loads(policy_path.read_text(encoding="utf-8"))
    index=root/"data/derived/career_index.sqlite"
    if not index.is_file():
        raise QueryError("index_missing", "Build the eligibility index before querying.")
    with contextlib.closing(sqlite3.connect(index.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        db.row_factory=sqlite3.Row
        metadata={r["key"]:json.loads(r["value"]) for r in db.execute("SELECT * FROM metadata")}
        if hashlib.sha256(policy_path.read_bytes()).hexdigest()!=metadata["policy_sha256"]:
            raise QueryError("stale_index", "Policy changed since index build. Rebuild explicitly.")
        overrides=root/"team_classification_overrides.json"
        if hashlib.sha256(overrides.read_bytes()).hexdigest()!=metadata.get("classification_sha256"):
            raise QueryError("stale_index", "Team classification overrides changed; rebuild explicitly.")
        manifest=json.loads((root/"data/derived/input_manifest.json").read_text(encoding="utf-8"))
        if manifest["sha256_before"]!=metadata["dataset_sha256"]:
            raise QueryError("stale_index", "Audit manifest and index refer to different snapshots.")
        result=query_index(db,request,policy,metadata)
    summary=public_summary(result)
    if write:
        folder=root/"outputs/answers"
        folder.mkdir(parents=True,exist_ok=True)
        stem=result["query_id"][:16]+"_page"+str(result["offset"])
        report=folder/(stem+".md")
        render_answer(result,report)
        (folder/(stem+".json")).write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding="utf-8")
        summary["local_answer_file"]=str(report.resolve())
        summary["elapsed_seconds"]=round(time.perf_counter()-start,4)
        runtime=json.loads((root/"agent_runtime.json").read_text(encoding="utf-8"))
        log={"recorded_utc":dt.datetime.now(dt.timezone.utc).isoformat(),"request":request,
             "summary":summary,"runtime":runtime,"tool_script_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
        with (root/"data/derived/agent_tool_runs.jsonl").open("a",encoding="utf-8") as f:
            f.write(json.dumps(log,ensure_ascii=False)+"\n")
    return summary


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--clubs",nargs="+")
    group.add_argument("--request",type=Path)
    parser.add_argument("--start-date")
    parser.add_argument("--end-date")
    parser.add_argument("--limit",type=int,default=50)
    parser.add_argument("--cursor")
    args=parser.parse_args()
    try:
        if args.request:
            if args.start_date or args.end_date or args.cursor or args.limit!=50:
                raise QueryError("unsupported_request", "Do not combine request-file mode with request overrides.")
            request=json.loads(args.request.read_text(encoding="utf-8"))
        else:
            request={"clubs":args.clubs,"page_size":args.limit}
            if args.start_date: request["start_date"]=args.start_date
            if args.end_date: request["end_date"]=args.end_date
            if args.cursor: request["cursor"]=args.cursor
        print(json.dumps(run(request),ensure_ascii=False,indent=2))
    except QueryError as e:
        print(json.dumps({"status":"error","code":e.code,"message":e.message,**e.details},ensure_ascii=False,indent=2))
        raise SystemExit(2)
    except (OSError,json.JSONDecodeError,sqlite3.Error):
        # Do not echo source values, arbitrary request-file text or private SQL rows.
        print(json.dumps({"status":"error","code":"runtime_error","message":"Could not read a valid local request/index. Check local files and setup."}))
        raise SystemExit(2)


if __name__=="__main__":
    main()

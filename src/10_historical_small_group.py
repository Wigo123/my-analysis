"""Selected-club historical birth-cohort query; identifying evidence stays local.

Season-level senior league evidence, not a claim of complete historical coverage.
Identifying answers are written locally; stdout contains aggregate findings only.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import sqlite3
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
POLICY_PATH=ROOT/('historical_scope36_policy.json' if (ROOT/'historical_scope36_policy.json').exists() else 'historical_expansion_policy.json')
POLICY=json.loads(POLICY_PATH.read_text(encoding='utf-8'))
PREFIX=POLICY.get('artifact_prefix','historical_expanded')
ALIASES={a.casefold():c['id'] for c in POLICY['clubs'] for a in c['aliases']+[c['id']]}
CLUB_NAMES={c['id']:c['name'] for c in POLICY['clubs']}


class HistoricalError(ValueError):pass


def birth_bounds(low,high):
    if type(low) is not int or type(high) is not int or not 1800<=low<=high<=2026:
        raise HistoricalError("Birth years must be integers in ascending order, between 1800 and 2026.")
    return low,high


def confirmed(candidate,review,clubs):
    item=review.get(candidate["player_id"],{})
    return (item.get("birth_year_verified") is True and item.get("birth_year")==int(candidate["birth_year"])
            and bool(item.get("birth_sources")) and all(item.get("clubs",{}).get(cid,{}).get("senior_competitive_verified") is True
            and bool(item.get("clubs",{}).get(cid,{}).get("sources")) for cid in clubs))


def choose(candidates,low,high,mode,review,clubs):
    birth_bounds(low,high)
    if mode not in {"dataset-supported","historical-verified"}:
        raise HistoricalError("Unsupported historical evidence mode.")
    cohort=[p for p in candidates if p.get("birth_year") is not None and low<=p["birth_year"]<=high]
    verified=[p for p in cohort if confirmed(p,review,clubs)]
    return (verified if mode=="historical-verified" else cohort),len(cohort),len(verified)


def query(clubs,low,high,mode="historical-verified",limit=100,root=ROOT,write=True):
    root=Path(root)
    birth_bounds(low,high)
    if not isinstance(clubs,list) or not 2<=len(clubs)<=len(POLICY['clubs']) or any(not isinstance(c,str) for c in clubs):
        raise HistoricalError(f"Select between two and {len(POLICY['clubs'])} distinct supported clubs.")
    ids=[ALIASES.get(" ".join(c.lower().split())) for c in clubs]
    if None in ids or len(set(ids))!=len(ids):
        raise HistoricalError("Unknown/ambiguous club or repeated alias. Use the selected-club policy; do not merge reserves with first teams.")
    if type(limit) is not int or not 1<=limit<=100:
        raise HistoricalError("Limit must be between 1 and 100.")
    manifest=json.loads((root/f"data/derived/{PREFIX}_manifest.json").read_text(encoding="utf-8"))
    policy_hash=hashlib.sha256((root/POLICY_PATH.name).read_bytes()).hexdigest()
    if manifest['policy_sha256']!=policy_hash or manifest['policy']!=POLICY['version']:
        raise HistoricalError('Expanded policy/index differs; rebuild before querying.')
    review_path=root/f"data/derived/{PREFIX}_verification.json"
    review_doc=json.loads(review_path.read_text(encoding="utf-8")) if review_path.exists() else {}
    if review_doc and review_doc.get("revision")!=manifest["revision"]:
        raise HistoricalError("Historical review refers to a different source revision.")
    hashes={f["kind"]:f["sha256"] for f in manifest["source_files"]}
    if review_doc and (review_doc.get("source_sha256")!=hashes or review_doc.get('policy_sha256')!=policy_hash):
        raise HistoricalError("Historical review and imported source checksums differ.")
    review=review_doc.get("players",{})
    with contextlib.closing(sqlite3.connect((root/f"data/derived/{PREFIX}.sqlite").resolve().as_uri()+"?mode=ro",uri=True)) as db:
        db.row_factory=sqlite3.Row
        internal=json.loads(db.execute("SELECT value FROM metadata WHERE key='manifest'").fetchone()[0])
        if internal!=manifest:
            raise HistoricalError("Historical database and manifest do not match.")
        placeholders=','.join('?' for _ in ids)
        candidates=[dict(r) for r in db.execute(f'''SELECT player_id,MAX(player_name) player_name,MIN(birth_year) birth_year,
            MAX(birth_value) birth_value,MAX(birth_precision) birth_precision
            FROM season_evidence WHERE eligibility_status='dataset_supported_senior_league'
            AND team_id IN ({placeholders}) GROUP BY player_id HAVING COUNT(DISTINCT team_id)=?''',ids+[len(ids)])]
        selected,cohort_count,verified_count=choose(candidates,low,high,mode,review,ids)
        selected.sort(key=lambda p:p["player_id"])
        total=len(selected);selected=selected[:limit]
        people=[]
        for p in selected:
            evidence=[]
            for cid in ids:
                row=db.execute('''SELECT team_id,team_name,season_name,competition_id,competition_name,
                    on_pitch_count,_source_row FROM season_evidence WHERE player_id=? AND team_id=?
                    AND eligibility_status='dataset_supported_senior_league' ORDER BY _source_row LIMIT 1''',(p["player_id"],cid)).fetchone()
                if row is None:raise HistoricalError("Supporting season evidence is missing.")
                evidence.append(dict(row))
            people.append({**p,"verification":review.get(p["player_id"],{}),"evidence":evidence,
                           "status":"externally_corroborated" if confirmed(p,review,ids) else "dataset_supported_not_externally_checked"})
        season_input=db.execute("SELECT COUNT(*) FROM season_evidence WHERE eligibility_status='dataset_supported_senior_league'").fetchone()[0]
    spec={"clubs":sorted(ids),"birth_year_from":low,"birth_year_to":high,"evidence_mode":mode,
          "revision":manifest["revision"],"policy":POLICY['version'],"policy_sha256":policy_hash,"limit":limit,
          "review_sha256":hashlib.sha256(review_path.read_bytes()).hexdigest() if review_path.exists() else None}
    qid=hashlib.sha256(json.dumps(spec,sort_keys=True).encode()).hexdigest()
    result={"status":"matched" if total else "no_verified_answer" if mode=="historical-verified" else "no_supported_answer",
            "query_id":qid,"clubs":[{"club_id":cid,"name":CLUB_NAMES[cid]} for cid in ids],
            "birth_year_from":low,"birth_year_to":high,"evidence_mode":mode,
            "dataset_supported_candidates":cohort_count,"externally_corroborated_candidates":verified_count,
            "total_matching_players":total,"returned_players":len(people),"truncated":total>len(people),
            "source_revision":manifest["revision"],"evidence_precision":"season totals; not match dates",
            "trace":[{"stage":"senior_league_season_rows","rows":season_input},
                     {"stage":"both_club_candidate_players","rows":len(candidates)},
                     {"stage":"birth_cohort_players","rows":cohort_count},
                     {"stage":"externally_corroborated_players","rows":verified_count},
                     {"stage":"mode_and_limit_returned","rows":len(people)}],
            "warnings":[f"Bounded {len(POLICY['clubs'])}-club scope; not an exhaustive historical or seven-league answer set.",
                        "Positive mapped senior domestic top-division season totals establish participation; squad counts are not used.",
                        "Season labels are preserved verbatim; no individual match date or season century was invented.",
                        "Birth-year filtering is separate from dates when the player played. This endpoint does not support played-in-decade queries.",
                        "External verification is agent-reviewed; source access/strength is documented locally, not a blind human gold label.",
                        "Other clubs, cup-only spells, missing profiles/birth dates and unresolved evidence can be absent."]}
    if write:
        folder=root/"outputs/answers";folder.mkdir(parents=True,exist_ok=True)
        path=folder/("expanded_"+qid[:16]+".md")
        text=["# Historical club intersection with birth-cohort filter","",
              "Generated by src/10_historical_small_group.py. Identifying evidence: keep local.","",
              "Clubs: "+", ".join(CLUB_NAMES[cid] for cid in ids)+".",
              f"Birth years: {low}-{high}, inclusive. Mode: {mode}. Supported candidates: {cohort_count}; externally corroborated: {verified_count}; returned: {len(people)} of {total}.","",
              "This is a bounded source-backed list, not a complete all-time list. Older spells can qualify even when neither club spell falls in the original post-2012 appearance window.",""]
        for p in people:
            text += ["## "+p["player_name"],"",f"Birth evidence: {p['birth_value']} (precision: {p['birth_precision']}). Status: {p['status']}.",""]
            for e in p["evidence"]:
                text += [f"- {e['team_name']}: season {e['season_name']}, {e['competition_name']}; {e['on_pitch_count']} on-pitch appearances. Source player_performances.csv record ordinal {e['_source_row']}; player ID {p['player_id']}. This is a season total, not a match-date citation."]
            v=p["verification"]
            if v:
                text += ["", "Birth source strength: "+v.get('birth_source_grade','see source notes')+".", "External birth corroboration:"]+["- [Birth source]("+u+")" for u in v.get("birth_sources",[])]
                for cid in ids:
                    text += ["",CLUB_NAMES[cid]+" external participation corroboration:"]+["- [Participation source]("+u+")" for u in v.get("clubs",{}).get(cid,{}).get("sources",[])]
                    if not v.get('clubs',{}).get(cid,{}).get('sources'):text += ['- No external corroboration reviewed for this requested club.']
                text += ["",v.get("notes","")]
            text += [""]
        text += ["## Limits",""]+["- "+s for s in result["warnings"]]
        text += ["", "Source revision: `"+manifest["revision"]+"`.",f"Each raw source checksum is in data/derived/{PREFIX}_manifest.json."]
        path.write_text("\n".join(text)+"\n",encoding="utf-8")
        (folder/(path.stem+".json")).write_text(json.dumps({**result,"people":people},indent=2,ensure_ascii=False),encoding="utf-8")
        result["local_answer_file"]=str(path.resolve())
        with (root/f"data/derived/{PREFIX}_runs.jsonl").open("a",encoding="utf-8") as f:
            f.write(json.dumps({"request":spec,"result":result,"model_id":"not exposed; current Codex session"})+"\n")
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--clubs",nargs="+",required=True)
    parser.add_argument("--birth-year-from",type=int,required=True)
    parser.add_argument("--birth-year-to",type=int,required=True)
    parser.add_argument("--evidence-mode",choices=["dataset-supported","historical-verified"],default="historical-verified")
    parser.add_argument("--limit",type=int,default=100)
    args=parser.parse_args()
    try:
        print(json.dumps(query(args.clubs,args.birth_year_from,args.birth_year_to,args.evidence_mode,args.limit),indent=2))
    except (HistoricalError,OSError,sqlite3.Error,json.JSONDecodeError) as e:
        message=str(e) if isinstance(e,HistoricalError) else "Historical index/review is unavailable or invalid; inspect local setup."
        print(json.dumps({"status":"error","message":message}));raise SystemExit(2)


if __name__=="__main__":main()

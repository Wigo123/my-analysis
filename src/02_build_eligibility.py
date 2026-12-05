"""Build an appearance-backed local index under an explicit frozen policy."""
from __future__ import annotations

import csv
import hashlib
import json
import re
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DERIVED = ROOT / "data/derived"
RESULTS = ROOT / "results"
RESERVE = re.compile(r"(?:^|[\W_])(?:u[- ]?\d{2}|ii|iii|b|reserves?|youth|primavera|castilla|jong)(?:$|[\W_])", re.I)


def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def positive_minutes(value):
    value = str(value).strip()
    return int(bool(re.fullmatch(r"\d+(?:\.\d+)?", value)) and float(value)>0)


def export(db, query, path):
    cur = db.execute(query)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([c[0] for c in cur.description])
        writer.writerows(cur)


def build(root=ROOT):
    root = Path(root)
    derived, results = root / "data/derived", root / "results"
    policy_path = root / "eligibility_policy.json"
    policy = json.loads(policy_path.read_text(encoding="utf-8"))
    override_path = root / "team_classification_overrides.json"
    overrides = json.loads(override_path.read_text(encoding="utf-8"))
    audit = json.loads((derived / "input_manifest.json").read_text(encoding="utf-8"))
    raw_hash = digest(root / "data/raw/archive.zip")
    if raw_hash != audit["sha256_before"]:
        raise RuntimeError("Raw archive does not match audited snapshot")
    pending = root / "work/career_index_pending.sqlite"
    pending.parent.mkdir(exist_ok=True)
    if pending.exists():
        raise RuntimeError("Pending index exists; inspect incomplete run before retrying")
    db = sqlite3.connect(pending, uri=True)
    db.execute("PRAGMA journal_mode=OFF")
    db.execute("PRAGMA synchronous=OFF")
    db.create_function("valid_positive_minutes",1,positive_minutes,deterministic=True)
    source = (derived / "audit.sqlite").resolve().as_uri() + "?mode=ro"
    db.execute("ATTACH DATABASE ? AS source", (source,))
    logs = []
    def log(stage, before, after, reason):
        logs.append(dict(stage=stage, input_rows=before, output_rows=after,
                         removed_or_collapsed_rows=before-after, reason=reason))
        print(f"{stage}: {before:,} -> {after:,}; {reason}", flush=True)
    def count(table):
        return db.execute("SELECT COUNT(*) FROM " + table).fetchone()[0]

    db.execute("CREATE TABLE competitions AS SELECT competition_id,name,type,sub_type,country_name,0 allowed FROM source.competitions")
    allowed = policy["included_competition_subtypes"]
    db.execute("UPDATE competitions SET allowed=1 WHERE sub_type IN (" + ",".join("?" for _ in allowed) + ") AND type<>?",
               (*allowed, policy["excluded_competition_type"]))
    db.execute("CREATE UNIQUE INDEX competitions_pk ON competitions(competition_id)")
    log("competition_map", count("competitions"), db.execute("SELECT COUNT(*) FROM competitions WHERE allowed=1").fetchone()[0], "Explicit senior-competition subtype allowlist; national/unknown classes not confirmed")
    country_args = ",".join("?" for _ in policy["countries"])
    params = (*policy["countries"], policy["start_date"], policy["end_date"])
    db.execute(f'''CREATE TEMP TABLE league_games AS SELECT g.* FROM source.games g
        JOIN source.competitions co USING(competition_id)
        WHERE co.country_name IN ({country_args}) AND co.type='domestic_league' AND co.sub_type='first_tier'
        AND g.date BETWEEN ? AND ?''', params)
    log("historical_league_games", count("source.games"), count("league_games"), "Seven countries' first-tier games within the frozen evidence window")
    db.execute('''CREATE TEMP TABLE league_teams AS
        SELECT home_club_id club_id, home_club_name game_name,date FROM league_games
        UNION ALL SELECT away_club_id,away_club_name,date FROM league_games''')
    db.execute('''CREATE TABLE clubs AS SELECT t.club_id,COALESCE(NULLIF(c.name,''),MAX(t.game_name)) name,
        COALESCE(c.club_code,'') club_code,MIN(t.date) first_seen,MAX(t.date) last_seen,COUNT(*) league_match_rows,
        'confirmed_historical_first_tier_entity' classification
        FROM league_teams t LEFT JOIN source.clubs c USING(club_id) GROUP BY t.club_id''')
    flags = []
    unresolved_flags = 0
    for cid, name, code in db.execute("SELECT club_id,name,club_code FROM clubs").fetchall():
        if RESERVE.search(name or "") or RESERVE.search(code or ""):
            override = overrides.get(cid,{})
            if override.get("classification") == "first_team" and override.get("source"):
                flags.append((cid,name,code,"resolved_first_team_override"))
            else:
                flags.append((cid, name, code, "unresolved_reserve_name_flag"))
                unresolved_flags += 1
                db.execute("UPDATE clubs SET classification='unresolved_reserve_name_flag' WHERE club_id=?", (cid,))
    db.execute("CREATE UNIQUE INDEX clubs_pk ON clubs(club_id)")
    nclubs = count("clubs")
    log("club_universe", count("league_teams"), nclubs, "Distinct historical league participant IDs; profiles enrich names, not membership")
    log("reserve_review", nclubs, nclubs-unresolved_flags, "Review name flags using documented first-team overrides; unresolved flags excluded; no parent-team merging")
    db.execute("CREATE TABLE players AS SELECT player_id,name FROM source.players")
    db.execute("CREATE UNIQUE INDEX players_pk ON players(player_id)")

    # Stage views keep losses visible. No source data are rewritten or dropped.
    stages = [
        ("windowed", "SELECT * FROM source.appearances WHERE date BETWEEN ? AND ?", (policy["start_date"], policy["end_date"]), "Inclusive frozen appearance dates"),
        ("with_game", "SELECT a.* FROM windowed a JOIN source.games g USING(game_id)", (), "Require a matching game"),
        ("in_universe", "SELECT a.* FROM with_game a JOIN clubs c ON c.club_id=a.player_club_id WHERE c.classification='confirmed_historical_first_tier_entity'", (), "Require a non-flagged historical first-tier club in the seven-country universe"),
        ("with_participant", "SELECT a.* FROM in_universe a JOIN source.games g USING(game_id) WHERE a.player_club_id IN(g.home_club_id,g.away_club_id) AND a.date=g.date AND a.competition_id=g.competition_id", (), "Require consistent match-time club, date and competition"),
        ("competitive", "SELECT a.* FROM with_participant a JOIN competitions co USING(competition_id) WHERE co.allowed=1", (), "Known senior competitive class; do not infer unknown competition eligibility"),
        ("with_identity", "SELECT a.* FROM competitive a JOIN players p USING(player_id) WHERE trim(p.name)<>''", (), "Require a resolvable player profile; missing identities are unresolved"),
        ("positive_minutes", "SELECT * FROM with_identity WHERE valid_positive_minutes(minutes_played)=1", (), "Strictly numeric positive participation; zero/blank/malformed values remain unconfirmed"),
    ]
    previous = count("source.appearances")
    for name, query, arguments, reason in stages:
        # TEMP tables support bound parameters and transparent stage row counts.
        db.execute("CREATE TEMP TABLE " + name + " AS " + query, arguments)
        current = count(name)
        log(name, previous, current, reason)
        previous = current
    db.execute('''CREATE TABLE eligible_appearances AS
        SELECT a.player_id,a.player_club_id club_id,a.game_id,a.date,a.competition_id,a.minutes_played,
               a._source_row source_row,g.url match_url
        FROM positive_minutes a JOIN source.games g USING(game_id)''')
    db.execute("CREATE INDEX eligible_search ON eligible_appearances(club_id,date,player_id)")
    db.execute("CREATE INDEX eligible_player ON eligible_appearances(player_id,club_id,date)")
    db.execute('''CREATE TABLE memberships AS SELECT player_id,club_id,MIN(date) first_appearance,
        MAX(date) last_appearance,COUNT(*) appearance_rows FROM eligible_appearances GROUP BY player_id,club_id''')
    db.execute("CREATE UNIQUE INDEX memberships_pk ON memberships(player_id,club_id)")
    log("distinct_memberships", count("eligible_appearances"), count("memberships"), "Collapse repeated qualifying appearances into one player/club membership; all evidence retained separately")
    manifest = {"policy_version": policy["policy_version"], "policy_sha256": digest(policy_path),
                "classification_sha256": digest(override_path),
                "dataset_sha256": raw_hash, "build_script_sha256": digest(Path(__file__)),
                "start_date": policy["start_date"], "end_date": policy["end_date"],
                "clubs_total": nclubs, "clubs_confirmed": nclubs-unresolved_flags,
                "club_name_flags": len(flags), "unresolved_club_name_flags": unresolved_flags,
                "eligible_appearance_rows": count("eligible_appearances"),
                "memberships": count("memberships"), "source_appearance_rows": count("source.appearances"),
                "model_calls": 0, "sqlite_version": sqlite3.sqlite_version,
                "scope": "Observed first-tier participation, not exhaustive all-time club list",
                "classification_method": "First-tier competition metadata plus reserve/youth name flags; not a full independent entity audit"}
    db.execute("CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT)")
    for key, value in manifest.items():
        db.execute("INSERT INTO metadata VALUES(?,?)", (key,json.dumps(value)))
    db.commit()
    export(db, "SELECT * FROM clubs ORDER BY club_id", derived / "club_universe.csv")
    export(db, "SELECT * FROM competitions ORDER BY competition_id", derived / "competition_map.csv")
    with (derived / "team_review_flags.csv").open("w", encoding="utf-8", newline="") as f:
        w=csv.writer(f); w.writerow(["club_id","name","club_code","status"]); w.writerows(flags)
    with (results / "eligibility_build.csv").open("w", encoding="utf-8", newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(logs[0])); w.writeheader(); w.writerows(logs)
    (derived / "eligibility_manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    summary = ["# Eligibility-index build", "", "Generated by src/02_build_eligibility.py. This is backend preparation, not a player coverage ranking.", "",
               f"Policy: {policy['policy_version']}; inclusive dates {policy['start_date']} through {policy['end_date']}.", "",
               "| Stage | Before | After | Reason |", "|---|---:|---:|---|"]
    summary += [f"| {r['stage']} | {r['input_rows']} | {r['output_rows']} | {r['reason']} |" for r in logs]
    summary += ["", "All appearances remain in the raw archive/audit database. Source joins, uncertain classifications and zero-minute exclusions are explicit. Identifying data stay in the local index. The club mapping uses source metadata and name flags; it is not an independently exhaustive entity classification.",
                "", "Unknown competitions, missing identities and unclassified records are unresolved, not evidence that no historical appearance exists. Loans count through participation; registrations and bench-only entries never supply membership.",
                "", "Raw SHA-256: `"+raw_hash+"`. No model calls, main ranking, hypothesis test or dashboard."]
    (results / "eligibility_summary.md").write_text("\n".join(summary)+"\n",encoding="utf-8")
    if digest(root / "data/raw/archive.zip") != raw_hash:
        raise RuntimeError("Raw archive changed during build")
    db.close()
    pending.replace(derived / "career_index.sqlite")
    print(json.dumps({"status":"built","clubs_confirmed":manifest["clubs_confirmed"],
                      "eligible_appearance_rows":manifest["eligible_appearance_rows"],
                      "memberships":manifest["memberships"],"raw_preserved":True}))
    return manifest


if __name__ == "__main__":
    build()

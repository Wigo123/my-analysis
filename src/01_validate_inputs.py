"""Audit the supplied ZIP locally; never print source records or modify raw inputs.

Run from project root with Python 3.12.14 and pandas 3.0.1.
Generated tables and documentation are owned by this script. No player ranking.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import platform
import sqlite3
import sys
import zipfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/archive.zip"
DERIVED = ROOT / "data/derived"
RESULTS = ROOT / "results"
CHUNK = 50000
SEED = 20261119

GRAINS = {
    "appearances": "One recorded player appearance in one match; participation semantics still require independent checks.",
    "club_games": "One participating team's perspective on one match; normally two rows per match.",
    "clubs": "One club profile snapshot, not one historical club-season.",
    "competitions": "One competition profile, not one competition-season.",
    "countries": "One country profile snapshot.",
    "game_events": "One recorded match event, potentially referencing multiple players.",
    "game_lineups": "One listed player in a match lineup, including bench listings; not necessarily an appearance.",
    "games": "One match, with home and away teams and competition.",
    "national_teams": "One national-team profile snapshot, not a club.",
    "player_valuations": "One recorded player market valuation on a date; candidate player/date grain is tested, not assumed.",
    "players": "One player profile snapshot, not the player's full career or one player-season.",
    "transfers": "One recorded player movement between source and destination clubs on a date; not proof of participation.",
}
KEYS = {
    "appearances": [("appearance_id",), ("game_id", "player_id")],
    "club_games": [("game_id", "club_id")],
    "clubs": [("club_id",)], "competitions": [("competition_id",)],
    "countries": [("country_id",)], "game_events": [("game_event_id",)],
    "game_lineups": [("game_lineups_id",), ("game_id", "player_id"), ("game_id", "player_id", "club_id")],
    "games": [("game_id",)], "national_teams": [("national_team_id",)],
    "player_valuations": [("player_id", "date")], "players": [("player_id",)],
    "transfers": [("player_id", "transfer_date"), ("player_id", "transfer_date", "from_club_id", "to_club_id")],
}

# Definition, units, semantic status. Interpretations are explicit, not fabricated publisher guarantees.
DEFS = {
    "appearance_id": ("Source appearance record identifier", "opaque identifier"),
    "game_id": ("Match identifier; joins games.game_id", "opaque identifier"),
    "player_id": ("Player identifier; joins players.player_id", "identifying opaque ID; local only"),
    "player_club_id": ("Team attributed to the player for this appearance, not their present-day team", "opaque team identifier"),
    "player_current_club_id": ("Current-club metadata recorded alongside the historical appearance", "opaque club identifier"),
    "date": ("Date of the table's event, match or valuation", "calendar date"),
    "player_name": ("Player display name", "identifying text; local only"),
    "competition_id": ("Competition identifier; joins competitions.competition_id", "opaque identifier"),
    "yellow_cards": ("Recorded yellow cards for this player in the match", "card count"),
    "red_cards": ("Recorded red cards; handling of second-yellow dismissals needs source verification", "card count"),
    "goals": ("Recorded player goals in the match", "goal count"),
    "assists": ("Recorded player assists in the match", "assist count"),
    "minutes_played": ("Recorded playing time; zero alone does not establish non-participation", "minutes"),
    "club_id": ("Club/team identifier; verify national-team and placeholder namespaces", "opaque identifier"),
    "own_goals": ("Goals scored by the focal team, not player own-goal incidents", "goal count"),
    "own_position": ("Focal team's league standing recorded with the match", "ordinal position; timing unverified"),
    "own_manager_name": ("Focal team's manager", "identifying text; local only"),
    "opponent_id": ("Opposing team identifier", "opaque identifier"),
    "opponent_goals": ("Goals scored by the opposing team", "goal count"),
    "opponent_position": ("Opponent's recorded league standing", "ordinal position; timing unverified"),
    "opponent_manager_name": ("Opponent manager", "identifying text; local only"),
    "hosting": ("Home/away perspective category", "category"),
    "is_win": ("Whether the focal team won", "1=win; 0=otherwise (publisher schema)"),
    "club_code": ("Source club slug/code", "text code"),
    "name": ("Entity's source display name; players.name identifies a person", "text"),
    "domestic_competition_id": ("Club profile's domestic competition, not complete historical membership", "opaque competition identifier"),
    "total_market_value": ("Aggregate squad market value snapshot; source formatting retained", "source-formatted currency; scale unverified"),
    "squad_size": ("Number of squad members in the profile snapshot", "players"),
    "average_age": ("Mean squad/player age in the profile snapshot", "years"),
    "foreigners_number": ("Players classified as foreign by the source", "players; classification unverified"),
    "foreigners_percentage": ("Share classified as foreign", "percentage points; source definition unverified"),
    "national_team_players": ("Squad members recorded as national-team players", "players"),
    "stadium_name": ("Stadium display name", "text"),
    "stadium_seats": ("Recorded stadium seating capacity", "seats"),
    "net_transfer_record": ("Net transfer balance in source formatting", "currency text; sign and scale unverified"),
    "coach_name": ("Profile's current coach name", "identifying text; local only"),
    "last_season": ("Last season associated with the profile", "season start-year label, not a date"),
    "filename": ("Name of the source raw file from which the profile came", "text; publisher schema"),
    "url": ("Source profile or match URL; person URLs are identifying", "URL; keep identifying URLs local"),
    "competition_code": ("Source competition slug/code", "text code"),
    "sub_type": ("Competition subtype, potentially distinguishing league tier", "category; review mapping"),
    "type": ("Table-specific category: competition class, event kind or lineup role", "category; not interchangeable across tables"),
    "country_id": ("Source country identifier; joins countries.country_id", "opaque identifier"),
    "country_name": ("Country display name", "text"),
    "country_code": ("Source country code", "text code; standard unverified"),
    "domestic_league_code": ("Competition's domestic league code", "source code; namespace unverified"),
    "confederation": ("Football confederation category", "category"),
    "total_clubs": ("Profile snapshot's associated club count", "clubs; population unverified"),
    "total_players": ("Profile snapshot's associated player count", "players; population unverified"),
    "game_event_id": ("Source match-event identifier", "opaque identifier"),
    "minute": ("Recorded match clock minute; added-time encoding needs review", "match minute"),
    "club_name": ("Team display name associated with the event", "text"),
    "description": ("Free-text event description; may identify people", "identifying free text; local only"),
    "player_in_id": ("Incoming/secondary player associated with the event", "identifying player ID; local only"),
    "player_assist_id": ("Assisting player associated with the event", "identifying player ID; local only"),
    "game_lineups_id": ("Source lineup-record identifier", "opaque identifier"),
    "position": ("Player profile role or match lineup position, depending on table", "category/text"),
    "number": ("Player's match shirt number", "shirt number, not player identity key"),
    "team_captain": ("Whether listed as team captain", "source boolean representation"),
    "season": ("Match season label", "season start year; verify competition calendar"),
    "round": ("Competition round/stage label", "text/category"),
    "home_club_id": ("Home-designated match participant", "opaque team identifier"),
    "away_club_id": ("Away-designated match participant", "opaque team identifier"),
    "home_club_goals": ("Home participant's recorded goals", "goal count"),
    "away_club_goals": ("Away participant's recorded goals", "goal count"),
    "home_club_position": ("Home team's recorded league standing", "ordinal position; timing unverified"),
    "away_club_position": ("Away team's recorded league standing", "ordinal position; timing unverified"),
    "home_club_manager_name": ("Home team's manager", "identifying text; local only"),
    "away_club_manager_name": ("Away team's manager", "identifying text; local only"),
    "stadium": ("Match venue", "text"),
    "attendance": ("Recorded attendance", "people"),
    "referee": ("Match referee", "identifying text; local only"),
    "home_club_formation": ("Home team's formation notation", "text/category"),
    "away_club_formation": ("Away team's formation notation", "text/category"),
    "home_club_name": ("Home participant's source display name", "text"),
    "away_club_name": ("Away participant's source display name", "text"),
    "aggregate": ("Source score/aggregate notation; exact interpretation unresolved", "source text; do not parse as a count"),
    "competition_type": ("Match competition-class category", "category"),
    "national_team_id": ("National-team profile identifier", "opaque team identifier"),
    "team_code": ("Source national-team slug/code", "text code"),
    "team_image_url": ("National-team image URL", "URL"),
    "fifa_ranking": ("Recorded FIFA ranking snapshot", "ordinal rank; snapshot date unverified"),
    "market_value_in_eur": ("Source estimate of market value", "euros; estimate, not transaction price"),
    "current_club_name": ("Current-club profile display name; not historical participation evidence", "text"),
    "current_club_id": ("Current-club profile metadata; temporal reference depends on table", "opaque club identifier"),
    "player_club_domestic_competition_id": ("Domestic competition metadata accompanying valuation", "opaque competition identifier; timing unverified"),
    "first_name": ("Player's first name", "identifying text; local only"),
    "last_name": ("Player's surname", "identifying text; local only"),
    "player_code": ("Player profile slug", "identifying text; local only"),
    "country_of_birth": ("Player's recorded birth country", "personal attribute; text"),
    "city_of_birth": ("Player's recorded birth city", "identifying personal attribute; local only"),
    "country_of_citizenship": ("Recorded citizenship", "personal attribute; text; multi-value encoding unverified"),
    "date_of_birth": ("Player birth date", "identifying calendar date; local only"),
    "sub_position": ("Detailed playing role", "category"),
    "foot": ("Preferred foot", "category"),
    "height_in_cm": ("Recorded player height", "centimetres"),
    "contract_expiration_date": ("Recorded contract end date; snapshot, not career endpoint", "calendar date/time"),
    "agent_name": ("Player representative/agency", "potentially identifying text; local only"),
    "image_url": ("Player portrait URL", "identifying URL; local only"),
    "international_caps": ("Recorded international appearance total", "caps; snapshot"),
    "international_goals": ("Recorded international goal total", "goals; snapshot"),
    "current_national_team_id": ("Current national-team profile reference", "opaque team identifier"),
    "current_club_domestic_competition_id": ("Current club's profile competition; not full career history", "opaque competition identifier"),
    "highest_market_value_in_eur": ("Highest recorded market-value estimate", "euros"),
    "transfer_date": ("Recorded effective transfer/movement date, possibly future-announced", "calendar date"),
    "transfer_season": ("Transfer season label", "source season text"),
    "from_club_id": ("Source team or placeholder entity for the movement", "opaque club identifier"),
    "to_club_id": ("Destination team or placeholder entity for the movement", "opaque club identifier"),
    "from_club_name": ("Source team/entity display name", "text"),
    "to_club_name": ("Destination team/entity display name", "text"),
    "transfer_fee": ("Transfer fee; publisher defines null as unknown and 0 as free transfer; no explicit loan status", "euros (publisher schema)"),
}

SCHEMA_BASE = "https://raw.githubusercontent.com/dcaribou/transfermarkt-datasets/master/transfermarkt_datasets/assets/"
SCHEMA_SOURCES = {t: SCHEMA_BASE + "cur_" + t + ".py" for t in
                  ["appearances", "transfers", "clubs", "games", "club_games", "game_lineups", "player_valuations"]}
VERIFIED_COLUMNS = {
    ("appearances", "player_club_id"), ("appearances", "player_current_club_id"),
    ("transfers", "transfer_fee"), ("transfers", "market_value_in_eur"),
    ("clubs", "filename"), ("club_games", "hosting"), ("club_games", "is_win"),
}


def column_definition(table, column):
    meaning, units = DEFS.get(column, ("UNRESOLVED: source definition required", "unknown"))
    if (table, column) == ("transfers", "market_value_in_eur"):
        meaning = "Player's estimated market value at the time of the transfer"
    if (table, column) == ("clubs", "total_market_value"):
        meaning = "Aggregated squad market value; publisher schema says millions of pounds, but this local column is entirely missing"
        units = "millions of GBP according to publisher schema; no local values to validate"
    status = "publisher description checked; moving source may differ from archive version" if (table, column) in VERIFIED_COLUMNS else "working interpretation; see unresolved qualifiers"
    return meaning, units, status

FKS = [
    ("appearances", "game_id", "games", "game_id"),
    ("appearances", "player_id", "players", "player_id"),
    ("appearances", "player_club_id", "clubs", "club_id"),
    ("appearances", "player_current_club_id", "clubs", "club_id"),
    ("appearances", "competition_id", "competitions", "competition_id"),
    ("club_games", "game_id", "games", "game_id"),
    ("club_games", "club_id", "clubs", "club_id"),
    ("club_games", "opponent_id", "clubs", "club_id"),
    ("clubs", "domestic_competition_id", "competitions", "competition_id"),
    ("competitions", "country_id", "countries", "country_id"),
    ("games", "competition_id", "competitions", "competition_id"),
    ("games", "home_club_id", "clubs", "club_id"),
    ("games", "away_club_id", "clubs", "club_id"),
    ("game_events", "game_id", "games", "game_id"),
    ("game_events", "player_id", "players", "player_id"),
    ("game_events", "player_in_id", "players", "player_id"),
    ("game_events", "player_assist_id", "players", "player_id"),
    ("game_events", "club_id", "clubs", "club_id"),
    ("game_lineups", "game_id", "games", "game_id"),
    ("game_lineups", "player_id", "players", "player_id"),
    ("game_lineups", "club_id", "clubs", "club_id"),
    ("national_teams", "country_id", "countries", "country_id"),
    ("player_valuations", "player_id", "players", "player_id"),
    ("player_valuations", "current_club_id", "clubs", "club_id"),
    ("player_valuations", "player_club_domestic_competition_id", "competitions", "competition_id"),
    ("players", "current_club_id", "clubs", "club_id"),
    ("players", "current_national_team_id", "national_teams", "national_team_id"),
    ("players", "current_club_domestic_competition_id", "competitions", "competition_id"),
    ("transfers", "player_id", "players", "player_id"),
    ("transfers", "from_club_id", "clubs", "club_id"),
    ("transfers", "to_club_id", "clubs", "club_id"),
]


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def q(name):
    return '"' + name.replace('"', '""') + '"'


def write_csv(name, rows):
    pd.DataFrame(rows).to_csv(RESULTS / name, index=False)


def scalar(db, sql, params=()):
    return db.execute(sql, params).fetchone()[0]


def main():
    DERIVED.mkdir(parents=True, exist_ok=True)
    RESULTS.mkdir(parents=True, exist_ok=True)
    work = ROOT / "work"
    work.mkdir(exist_ok=True)
    temporary = work / "audit_pending.sqlite"
    if temporary.exists():
        raise RuntimeError("Pending audit database exists. Inspect it before choosing a new run path.")
    before = sha(RAW)
    (DERIVED / "audit_scan_source.py").write_bytes(Path(__file__).read_bytes())
    db = sqlite3.connect(temporary)
    db.execute("PRAGMA journal_mode=OFF")
    db.execute("PRAGMA synchronous=OFF")
    db.execute("PRAGMA temp_store=FILE")
    db.execute("PRAGMA cache_size=-65536")
    quality, columns, dates, key_results, joins, members = [], [], [], [], [], []
    schemas = {}
    with zipfile.ZipFile(RAW) as z:
        for member in z.infolist():
            if not member.filename.endswith(".csv"):
                continue
            table = Path(member.filename).stem
            if table not in GRAINS:
                raise ValueError("Unexpected table; extend the audit specification first")
            h = hashlib.sha256()
            with z.open(member) as f:
                for b in iter(lambda: f.read(1024 * 1024), b""):
                    h.update(b)
            members.append({"filename": member.filename, "uncompressed_bytes": member.file_size,
                            "sha256": h.hexdigest()})
            with z.open(member) as f:
                header = next(csv.reader(io.TextIOWrapper(f, encoding="utf-8-sig")))
            if len(header) != len(set(header)):
                raise ValueError("Duplicate source column names; stop rather than silently rename")
            schemas[table] = header
            stats = {c: {"missing": 0, "tokens": 0, "numeric": 0, "nonmissing": 0,
                          "numeric_min": None, "numeric_max": None,
                          "date_min": None, "date_max": None, "invalid_date": 0} for c in header}
            n = 0
            with z.open(member) as f:
                for chunk in pd.read_csv(f, dtype=str, keep_default_na=False, na_filter=False,
                                         chunksize=CHUNK, encoding="utf-8-sig", skip_blank_lines=False):
                    for c in header:
                        s = chunk[c].str.strip()
                        missing = s.eq("")
                        present = s[~missing]
                        st = stats[c]
                        st["missing"] += int(missing.sum())
                        st["nonmissing"] += len(present)
                        st["tokens"] += int(present.str.lower().isin(["na", "n/a", "null", "none", "nan"]).sum())
                        # Do not expose identifying values or their ranges to the model.
                        if c.endswith("_id") or c in {"number"}:
                            continue
                        if c in {"date", "transfer_date", "date_of_birth", "contract_expiration_date"}:
                            d = pd.to_datetime(present, errors="coerce", format="mixed", utc=True)
                            st["invalid_date"] += int(d.isna().sum())
                            if d.notna().any():
                                lo, hi = d.min().isoformat(), d.max().isoformat()
                                st["date_min"] = min(st["date_min"] or lo, lo)
                                st["date_max"] = max(st["date_max"] or hi, hi)
                        else:
                            numeric = pd.to_numeric(present, errors="coerce").dropna()
                            st["numeric"] += len(numeric)
                            if len(numeric):
                                lo, hi = float(numeric.min()), float(numeric.max())
                                st["numeric_min"] = min(st["numeric_min"] if st["numeric_min"] is not None else lo, lo)
                                st["numeric_max"] = max(st["numeric_max"] if st["numeric_max"] is not None else hi, hi)
                    chunk["_row_hash"] = pd.util.hash_pandas_object(chunk[header], index=False).astype(str)
                    chunk["_source_row"] = range(n + 2, n + len(chunk) + 2)
                    chunk.to_sql(table, db, if_exists="append", index=False, chunksize=2000)
                    n += len(chunk)
            print(f"Imported {table}: {n:,} source rows, 0 filtered/dropped", flush=True)
            for c, st in stats.items():
                definition, unit, definition_status = column_definition(table, c)
                inferred = "text"
                if c.endswith("_id"):
                    inferred = "identifier (stored as text)"
                elif st["date_min"]:
                    inferred = "date/time"
                elif st["nonmissing"] and st["numeric"] == st["nonmissing"]:
                    inferred = "numeric (stored as original text)"
                elif not st["nonmissing"]:
                    inferred = "all missing"
                columns.append({"table": table, "column": c, "inferred_type": inferred,
                                "meaning": definition, "units": unit,
                                "definition_status": definition_status,
                                "missing_rows": st["missing"], "missing_pct": 100 * st["missing"] / n if n else 0,
                                "literal_missing_tokens": st["tokens"],
                                "numeric_min": st["numeric_min"], "numeric_max": st["numeric_max"]})
                if c in {"date", "transfer_date", "date_of_birth", "contract_expiration_date"}:
                    dates.append({"table": table, "column": c, "date_min": st["date_min"],
                                  "date_max": st["date_max"], "missing_rows": st["missing"],
                                  "invalid_nonempty_dates": st["invalid_date"]})
            indexes = {(c,) for c in header if c.endswith("_id")} | set(KEYS[table]) | {("_row_hash",)}
            for i, key in enumerate(sorted(indexes)):
                db.execute(f'CREATE INDEX {q(table + "_idx_" + str(i))} ON {q(table)} ({",".join(map(q,key))})')
            db.commit()
            all_cols = ",".join(map(q, header))
            # Hash is only a candidate filter. Full original strings resolve hash collisions exactly.
            duplicates = scalar(db, f'''SELECT COALESCE(SUM(n-1),0) FROM
                (SELECT COUNT(*) n FROM {q(table)} WHERE _row_hash IN
                (SELECT _row_hash FROM {q(table)} GROUP BY _row_hash HAVING COUNT(*)>1)
                GROUP BY {all_cols} HAVING COUNT(*)>1)''')
            for key in KEYS[table]:
                cols = ",".join(map(q, key))
                missing_pred = " OR ".join(f"TRIM({q(c)})=''" for c in key)
                k_missing = scalar(db, f'SELECT COUNT(*) FROM {q(table)} WHERE {missing_pred}')
                group_count, excess = db.execute(f'''SELECT COUNT(*), COALESCE(SUM(n-1),0) FROM
                    (SELECT COUNT(*) n FROM {q(table)} WHERE NOT ({missing_pred})
                     GROUP BY {cols} HAVING COUNT(*)>1)''').fetchone()
                key_results.append({"table": table, "candidate_key": "+".join(key),
                                    "rows_with_missing_key": k_missing, "duplicate_nonempty_key_groups": group_count,
                                    "excess_rows_on_nonempty_key": excess})
            quality.append({"table": table, "rows": n, "columns": len(header),
                            "exact_duplicate_excess_rows": duplicates,
                            "missing_cells": sum(st["missing"] for st in stats.values()),
                            "row_grain": GRAINS[table]})
            print(f"Profiled {table}: exact duplicate excess {duplicates:,}; no rows removed", flush=True)

    for src, col, target, key in FKS:
        source_rows = scalar(db, f'SELECT COUNT(*) FROM {q(src)}')
        nulls = scalar(db, f'SELECT COUNT(*) FROM {q(src)} WHERE TRIM({q(col)})=\'\'')
        # Parent counts make fan-out visible without producing a large duplicated join.
        result = db.execute(f'''WITH parent AS
            (SELECT {q(key)} k, COUNT(*) n FROM {q(target)} WHERE TRIM({q(key)})<>'' GROUP BY {q(key)})
            SELECT COALESCE(SUM(CASE WHEN p.k IS NULL THEN 1 ELSE 0 END),0),
                   COALESCE(SUM(COALESCE(p.n,0)),0),
                   COALESCE(SUM(CASE WHEN p.n>1 THEN 1 ELSE 0 END),0)
            FROM {q(src)} s LEFT JOIN parent p ON s.{q(col)}=p.k
            WHERE TRIM(s.{q(col)})<>\'\' ''').fetchone()
        unmatched, inner_rows, fanout = result
        distinct_orphans = scalar(db, f'''SELECT COUNT(DISTINCT s.{q(col)}) FROM {q(src)} s
            WHERE TRIM(s.{q(col)})<>'' AND NOT EXISTS
            (SELECT 1 FROM {q(target)} p WHERE p.{q(key)}=s.{q(col)})''')
        national_matches = None
        if target == "clubs":
            national_matches = scalar(db, f'''SELECT COUNT(*) FROM {q(src)} s
                WHERE TRIM(s.{q(col)})<>'' AND NOT EXISTS
                (SELECT 1 FROM clubs c WHERE c.club_id=s.{q(col)}) AND EXISTS
                (SELECT 1 FROM national_teams nt WHERE nt.national_team_id=s.{q(col)})''')
        joins.append({"source_table": src, "source_column": col, "target_table": target,
                      "target_key": key, "source_rows": source_rows, "blank_source_key_rows": nulls,
                      "unmatched_nonempty_rows": unmatched, "unmatched_distinct_keys": distinct_orphans,
                      "inner_join_rows": inner_rows, "source_rows_with_parent_fanout": fanout,
                      "unmatched_rows_matching_national_team_id": national_matches})
        print(f"Join {src}.{col} -> {target}.{key}: {source_rows:,} before, {inner_rows:,} inner-join rows; {unmatched:,} unmatched nonempty, {nulls:,} blank", flush=True)

    checks = []
    def check(label, sql):
        checks.append({"check": label, "count": scalar(db, sql)})
    check("games_not_exactly_two_club_games_rows", "SELECT COUNT(*) FROM games g WHERE (SELECT COUNT(*) FROM club_games c WHERE c.game_id=g.game_id)<>2")
    check("appearance_club_not_a_match_participant", "SELECT COUNT(*) FROM appearances a JOIN games g USING(game_id) WHERE a.player_club_id NOT IN (g.home_club_id,g.away_club_id)")
    check("appearance_date_differs_from_game_date", "SELECT COUNT(*) FROM appearances a JOIN games g USING(game_id) WHERE substr(a.date,1,10)<>substr(g.date,1,10)")
    check("appearance_competition_differs_from_game", "SELECT COUNT(*) FROM appearances a JOIN games g USING(game_id) WHERE a.competition_id<>g.competition_id")
    check("appearance_match_club_differs_from_current_club", "SELECT COUNT(*) FROM appearances WHERE player_club_id<>player_current_club_id")
    check("appearances_with_zero_recorded_minutes", "SELECT COUNT(*) FROM appearances WHERE trim(minutes_played)<>'' AND CAST(minutes_played AS REAL)=0")
    check("appearances_with_negative_recorded_minutes", "SELECT COUNT(*) FROM appearances WHERE trim(minutes_played)<>'' AND CAST(minutes_played AS REAL)<0")
    check("transfers_same_source_and_destination", "SELECT COUNT(*) FROM transfers WHERE trim(from_club_id)<>'' AND from_club_id=to_club_id")
    check("transfers_after_latest_appearance_date", "SELECT COUNT(*) FROM transfers WHERE transfer_date>(SELECT MAX(date) FROM appearances)")
    check("club_and_national_team_ids_overlap", "SELECT COUNT(*) FROM clubs c JOIN national_teams n ON n.national_team_id=c.club_id")
    for role, n, missing in db.execute('''SELECT l.type,COUNT(*),SUM(CASE WHEN a.appearance_id IS NULL THEN 1 ELSE 0 END)
        FROM game_lineups l LEFT JOIN appearances a ON a.game_id=l.game_id AND a.player_id=l.player_id
        GROUP BY l.type'''):
        checks.append({"check": "lineup_role_"+role+"_rows", "count": n})
        checks.append({"check": "lineup_role_"+role+"_without_matching_appearance", "count": missing})

    coverage_sql = '''WITH teams AS (
        SELECT game_id,competition_id,season,date,home_club_id club_id FROM games
        UNION ALL SELECT game_id,competition_id,season,date,away_club_id FROM games),
        games_coverage AS (SELECT competition_id,season,club_id,COUNT(*) game_rows,MIN(date) first_game,MAX(date) last_game
            FROM teams GROUP BY competition_id,season,club_id),
        appearance_coverage AS (SELECT g.competition_id,g.season,a.player_club_id club_id,COUNT(*) appearance_rows,
            COUNT(DISTINCT a.game_id) games_with_appearances,MIN(a.date) first_appearance,MAX(a.date) last_appearance
            FROM appearances a JOIN games g USING(game_id) GROUP BY g.competition_id,g.season,a.player_club_id)
        SELECT gc.*,COALESCE(ac.appearance_rows,0) appearance_rows,COALESCE(ac.games_with_appearances,0) games_with_appearances,
            ac.first_appearance,ac.last_appearance FROM games_coverage gc LEFT JOIN appearance_coverage ac
            USING(competition_id,season,club_id) ORDER BY gc.competition_id,gc.season,gc.club_id'''
    coverage = pd.read_sql_query(coverage_sql, db)
    coverage.to_csv(RESULTS / "coverage_by_club_season.csv", index=False)
    matched_a = scalar(db, "SELECT COUNT(*) FROM appearances a JOIN games g USING(game_id)")
    print(f"Coverage join: {scalar(db,'SELECT COUNT(*) FROM appearances'):,} appearances before, {matched_a:,} joined; output {len(coverage):,} club/competition/season groups", flush=True)

    write_csv("input_quality.csv", quality)
    write_csv("column_quality.csv", columns)
    write_csv("date_coverage.csv", dates)
    write_csv("key_quality.csv", key_results)
    write_csv("join_quality.csv", joins)
    write_csv("audit_checks.csv", checks)
    write_scope_coverage(db)
    after = sha(RAW)
    if before != after:
        raise RuntimeError("RAW CHECKSUM CHANGED; audit cannot be accepted")
    manifest = {"audit_date": "2026-11-19", "raw_file": "data/raw/archive.zip", "raw_bytes": RAW.stat().st_size,
                "sha256_before": before, "sha256_after": after, "raw_preserved": True,
                "members": members, "schemas": schemas, "python": platform.python_version(),
                "pandas": pd.__version__, "sqlite": sqlite3.sqlite_version,
                "script_sha256": sha(Path(__file__)), "seed": SEED,
                "model_runtime": "Codex desktop chat, permitted by user; no nested model/API calls in audit",
                "exact_session_model_id": "not exposed to audit process; record UI value if available",
                "privacy": "identifying records stay in local archive/database/verification worksheet; terminal logs are aggregates",
                "missing_definition": "empty or whitespace-only; literal NA/N/A/null/none/nan separately counted, not automatically recoded",
                "source_row_definition": "CSV record ordinal plus header (not physical line if multiline fields)",
                "all_rows_retained": True}
    (DERIVED / "input_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    write_docs(manifest, quality, columns, dates, key_results, joins, checks)
    db.close()
    temporary.replace(DERIVED / "audit.sqlite")
    print("Audit complete; raw SHA-256 unchanged; main analysis not run.", flush=True)


def write_scope_coverage(db):
    countries = ["England", "Spain", "Germany", "Italy", "France", "Portugal", "Netherlands"]
    placeholders = ",".join("?" for _ in countries)
    query = f'''WITH ap_games AS (SELECT DISTINCT game_id FROM appearances)
        SELECT co.country_name,co.competition_id,g.season,COUNT(*) game_rows,
        MIN(g.date) first_game,MAX(g.date) last_game,
        SUM(CASE WHEN ap.game_id IS NOT NULL THEN 1 ELSE 0 END) games_with_appearances
        FROM games g JOIN competitions co USING(competition_id)
        LEFT JOIN ap_games ap USING(game_id)
        WHERE co.country_name IN ({placeholders}) AND co.type='domestic_league' AND co.sub_type='first_tier'
        GROUP BY co.country_name,co.competition_id,g.season ORDER BY co.country_name,g.season'''
    scope = pd.read_sql_query(query, db, params=countries)
    scope.to_csv(RESULTS / "scope_coverage.csv", index=False)
    summary = scope.groupby("country_name", as_index=False).agg(
        game_rows=("game_rows", "sum"), first_game=("first_game", "min"),
        last_game=("last_game", "max"), games_with_appearances=("games_with_appearances", "sum"))
    summary["games_without_appearance_rows"] = summary.game_rows - summary.games_with_appearances
    summary.to_csv(RESULTS / "scope_summary.csv", index=False)
    print(f"Scope coverage: seven-country first-tier filter retained {int(scope.game_rows.sum()):,} game rows; {len(scope):,} league-season groups; descriptive audit only", flush=True)


def refresh_reports():
    """Reuse completed measurements, supplement documented key tests, regenerate docs.

    Preserve the scan-source snapshot/hash. This mode does not redo the source scan
    or compute any career ranking. New evidence checks read the local database only.
    """
    path = DERIVED / "input_manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if sha(RAW) != manifest["sha256_before"]:
        raise RuntimeError("Raw checksum no longer matches audited input")
    db = sqlite3.connect("file:" + (DERIVED / "audit.sqlite").as_posix() + "?mode=ro", uri=True)
    def records(name):
        return pd.read_csv(RESULTS / name, keep_default_na=False).to_dict("records")
    quality, columns, dates = records("input_quality.csv"), records("column_quality.csv"), records("date_coverage.csv")
    keys, joins, checks = records("key_quality.csv"), records("join_quality.csv"), records("audit_checks.csv")
    seen = {(r["table"], r["candidate_key"]) for r in keys}
    for table, candidates in KEYS.items():
        for key in candidates:
            if (table, "+".join(key)) in seen:
                continue
            pred = " OR ".join(f"TRIM({q(c)})=''" for c in key)
            groups, extra = db.execute(f'''SELECT COUNT(*),COALESCE(SUM(n-1),0) FROM
                (SELECT COUNT(*) n FROM {q(table)} WHERE NOT ({pred})
                GROUP BY {','.join(map(q,key))} HAVING COUNT(*)>1)''').fetchone()
            keys.append({"table": table, "candidate_key": "+".join(key),
                         "rows_with_missing_key": scalar(db, f'SELECT COUNT(*) FROM {q(table)} WHERE {pred}'),
                         "duplicate_nonempty_key_groups": groups, "excess_rows_on_nonempty_key": extra})
            print(f"Supplemental candidate-key check {table}: {groups:,} duplicate groups, {extra:,} excess; no rows removed", flush=True)
    for item in columns:
        meaning, units, status = column_definition(item["table"], item["column"])
        item.update(meaning=meaning, units=units, definition_status=status)
    write_csv("column_quality.csv", columns)
    write_csv("key_quality.csv", keys)
    write_scope_coverage(db)
    manifest["report_script_sha256"] = sha(Path(__file__))
    manifest["schema_definition_sources"] = SCHEMA_SOURCES
    manifest["audit_scan_source_snapshot"] = "data/derived/audit_scan_source.py"
    manifest["sha256_after"] = sha(RAW)
    assert manifest["sha256_before"] == manifest["sha256_after"]
    path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    write_docs(manifest, quality, columns, dates, keys, joins, checks)
    db.close()
    print("Reports refreshed; original scan provenance retained; raw checksum unchanged.")


def write_docs(manifest, quality, columns, dates, keys, joins, checks):
    def md_table(headers, rows):
        return ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)] + ["| " + " | ".join(str(v if v is not None else "").replace("|", "\\|").replace("\n", " ") for v in row) + " |" for row in rows]
    lines = ["# Dataset dictionary and audit", "", "Generated by `src/01_validate_inputs.py` on 19 November 2026. All 12 ZIP members were audited locally. No main research ranking, hypothesis test or dashboard was run.", "",
             "## Source, preservation and execution", "", "Source supplied by user: https://www.kaggle.com/datasets/davidcariboo/player-scores. Publisher: https://github.com/dcaribou/transfermarkt-datasets. Exact Kaggle version and original download date are unknown.", "",
             f"Raw archive: `data/raw/archive.zip`, {manifest['raw_bytes']:,} bytes. SHA-256 before and after: `{manifest['sha256_before']}`. Checksums match; all source records were retained. No extraction or raw edits.", "",
             f"Runtime: Python {manifest['python']}, pandas {manifest['pandas']}, SQLite {manifest['sqlite']}. The audit itself makes no model/API calls. Full local records and the derived database contain identifying information and must remain local. Only aggregates were returned to Codex. User confirmed Codex permission; this is not a claim of provider retention/training guarantees.", "",
             "Counts exclude the CSV header. All source values are retained as strings in `data/derived/audit.sqlite`, with `_source_row` (CSV record ordinal counting the header as 1) and `_row_hash` added for audit provenance. Multiline fields mean this ordinal need not equal a physical text-file line. Generated source hashes and schemas: `data/derived/input_manifest.json`.", "",
             "## Audit definitions", "", "Missing means empty or whitespace-only. Literal NA/N/A/null/none/nan strings are separately counted, not silently converted. Duplicate excess means rows beyond the first identical original row; a hash finds candidates and a full-column comparison resolves them exactly. Candidate-key duplicates exclude blank keys, whose row counts are reported separately. No duplicates were removed.", "",
             "Observed min/max dates do not establish complete history. All table date fields, including profile birth/contract dates, are separately labeled; they are not interchangeable coverage windows. Numeric ranges are diagnostic, not semantic validation. IDs are text even if numeric-looking. Full per-column metrics: `results/column_quality.csv`.", "",
             "## Table inventory and row grains", ""]
    lines += md_table(["Table", "Rows", "Columns", "Exact duplicate excess", "One row represents"], [(r["table"]+".csv",r["rows"],r["columns"],r["exact_duplicate_excess_rows"],r["row_grain"]) for r in quality])
    lines += ["", "## Observed dates", ""]
    lines += md_table(["Table", "Column", "Earliest parsed", "Latest parsed", "Missing", "Invalid nonempty"], [(r["table"],r["column"],r["date_min"],r["date_max"],r["missing_rows"],r["invalid_nonempty_dates"]) for r in dates])
    lines += ["", "## Column meanings, units and missingness", "", "Meanings below are working interpretations from schema/table context, not a claim that every source definition has been independently verified. Qualifiers mark unresolved units or semantics. Every observed column is listed; unknown columns must be resolved before use. Per-column verification status is in results/column_quality.csv. Publisher descriptions were checked for match-time/current club distinctions, transfer fee/value units, source filenames and club-game win/hosting semantics.", "", "Source schema references (moving master branch, not a verified version of this archive):"]
    lines += [f"- {table}: {url}" for table, url in SCHEMA_SOURCES.items()]
    for item in quality:
        table = item["table"]
        lines += ["", "### "+table+".csv", "", GRAINS[table], ""]
        lines += md_table(["Column", "Working meaning", "Units", "Inferred type", "Missing rows", "Missing %"], [(c["column"],c["meaning"],c["units"],c["inferred_type"],c["missing_rows"],f"{c['missing_pct']:.3f}") for c in columns if c["table"]==table])
    lines += ["", "## Keys and joins", "", "Candidate-key tests: `results/key_quality.csv`. Foreign-key relationships and measured cardinality/fan-out: `results/join_quality.csv`. An inner join discards blank/unmatched keys; the audit reports these counts but never silently drops the underlying rows. A target with duplicate keys can multiply rows. Missing club references may represent out-of-scope clubs, placeholders, or national teams; a match to the national-team ID namespace is a diagnostic, not proof of semantic identity.", ""]
    lines += md_table(["Source", "Target", "Source rows", "Blank keys", "Unmatched nonempty", "Inner-join rows", "Rows with fan-out"], [(r["source_table"]+"."+r["source_column"],r["target_table"]+"."+r["target_key"],r["source_rows"],r["blank_source_key_rows"],r["unmatched_nonempty_rows"],r["inner_join_rows"],r["source_rows_with_parent_fanout"]) for r in joins])
    lines += ["", "## Consistency checks", ""]
    lines += md_table(["Check", "Count"], [(r["check"],r["count"]) for r in checks])
    lines += ["", "## Coverage and limitations", "",
              "`results/coverage_by_club_season.csv` reports every observed club/competition/season's match dates and appearance dates, match-row counts and games with appearances. `results/scope_coverage.csv` separately profiles the seven selected countries' first-tier domestic leagues by season, including games with appearance evidence; `results/scope_summary.csv` summarizes by country and counts games with no appearance rows. Presence of some appearances does not establish a complete lineup. These reports do not certify a complete schedule, entire career or every historical top-division participant. Historical club inclusion must come from actual games, not a current profile league field. The final cutoff is not frozen by this audit.", "",
              "Publisher notice: https://github.com/dcaribou/transfermarkt-datasets/discussions/383. Use local measured dates above for this archive; the notice is contextual and may describe a different snapshot. Announced future transfers are not evidence of completed participation.", "",
              "Transfers contain no explicit loan-status or registration-status field. A zero fee must not be interpreted as a loan. Lineup rows include players who may not have entered play; use actual appearance evidence and independently check zero-minute cases. Reserve/youth/B-team status is not an explicit reviewed entity mapping in this audit. Club/national-team and competition classification must be resolved before eligibility.", "",
              "The subsequent working-tool policy is now adopted in eligibility_policy.json: exclude reserve/youth/B-team appearances; do not count registrations or bench listings alone; include loan-club appearances while deduplicating repeated spells; count cup/continental appearances once a club qualifies through historical top-division participation. Zero-minute records remain unresolved without additional evidence. Read team_classification_overrides.json for sourced first-team name exceptions. Senior/competitive classification, source namespaces and unknown records remain explicit rather than inferred from absent rows. Audit measurements do not by themselves establish complete career histories.", "",
              "Market values are estimates, not fees or observed sales prices. Profile totals and current clubs are snapshots. Missing values, unmatched IDs and uneven temporal coverage limit reconstruction. No missing career record is proof that a player never represented a club.", "",
              "The data audit reports aggregates. Keep record-level verification material local."]
    (ROOT / "data/README.md").write_text("\n".join(lines)+"\n", encoding="utf-8")
    summary = ["# Aggregate audit summary", "", "Generated by src/01_validate_inputs.py. No player-identifying records below.", ""]
    summary += md_table(["Table", "Rows", "Columns", "Exact duplicate excess"], [(r["table"],r["rows"],r["columns"],r["exact_duplicate_excess_rows"]) for r in quality])
    summary += ["", "## Dates", ""] + md_table(["Table", "Field", "Min", "Max", "Invalid"], [(r["table"],r["column"],r["date_min"],r["date_max"],r["invalid_nonempty_dates"]) for r in dates])
    summary += ["", "## Checks", ""] + md_table(["Check", "Count"], [(r["check"],r["count"]) for r in checks])
    summary += ["", "## Nonunique keys", ""] + md_table(["Table", "Key", "Blank-key rows", "Duplicate groups", "Excess"], [(r["table"],r["candidate_key"],r["rows_with_missing_key"],r["duplicate_nonempty_key_groups"],r["excess_rows_on_nonempty_key"]) for r in keys if r["rows_with_missing_key"] or r["duplicate_nonempty_key_groups"]])
    summary += ["", "## Unmatched joins", ""] + md_table(["Source", "Target", "Unmatched rows", "Blank", "Fanout"], [(r["source_table"]+"."+r["source_column"],r["target_table"],r["unmatched_nonempty_rows"],r["blank_source_key_rows"],r["source_rows_with_parent_fanout"]) for r in joins if r["unmatched_nonempty_rows"] or r["blank_source_key_rows"] or r["source_rows_with_parent_fanout"]])
    summary += ["", "Raw archive hash unchanged. Definitions, complete missingness and limitations: data/README.md and companion CSVs. No final cutoff, global eligibility mapping or research ranking has been chosen."]
    (RESULTS / "audit_summary.md").write_text("\n".join(summary)+"\n", encoding="utf-8")


if __name__ == "__main__":
    if sys.argv[1:] == ["--refresh-reports"]:
        refresh_reports()
    elif sys.argv[1:]:
        raise SystemExit("Usage: 01_validate_inputs.py [--refresh-reports]")
    else:
        main()

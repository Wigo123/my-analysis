"""Rank observed club pairs and test the descriptive career-variety hypothesis."""
import csv
import io
import json
import math
import platform
import sqlite3
import statistics
import zipfile
from collections import Counter, defaultdict
from contextlib import closing
from importlib import import_module
from itertools import combinations
from pathlib import Path

from reportlab import Version as reportlab_version
from reportlab.graphics import renderSVG
from reportlab.graphics.shapes import Circle, Drawing, Line, String
from reportlab.lib import colors


ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
LOCAL = RESULTS / "local"
SOURCE = import_module("02_build_eligibility")
CONFIRMED = "confirmed_historical_first_tier_entity"


def load_json(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def write_csv(path, columns, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(columns)
        writer.writerows(rows)


def source_rows(archive, name):
    with archive.open(name + ".csv") as member:
        yield from csv.DictReader(io.TextIOWrapper(member, encoding="utf-8-sig"))


def read_evidence(archive, policy, selected, audit):
    def keyed(name, key):
        records = list(source_rows(archive, name))
        rows = {r[key]: r for r in records}
        if "" in rows or len(rows) != len(records):
            raise ValueError(f"Missing or duplicate lookup key in {name}")
        return rows

    competitions = keyed("competitions", "competition_id")
    clubs = keyed("clubs", "club_id")
    games = keyed("games", "game_id")
    players = keyed("players", "player_id")
    nations = keyed("national_teams", "national_team_id")
    allowed = {cid for cid, row in competitions.items()
               if row["sub_type"] in policy["included_competition_subtypes"]
               and row["type"] != policy["excluded_competition_type"]}
    leagues = {cid for cid in allowed if competitions[cid]["type"] == "domestic_league"
               and competitions[cid]["sub_type"] == "first_tier"
               and competitions[cid]["country_name"] in policy["countries"]}
    overrides = load_json("team_classification_overrides.json")
    outside_clubs = set()
    for cid, club in clubs.items():
        flagged = any(SOURCE.RESERVE.search(club[field]) for field in ("name", "club_code"))
        override = overrides.get(cid, {})
        reviewed = override.get("classification") == "first_team" and override.get("source")
        if cid not in selected and cid not in nations and club["name"].strip() and (not flagged or reviewed):
            outside_clubs.add(cid)
    audit.append(("outside_club_identity", len(clubs), len(outside_clubs),
                  "Outside universe, named club profile, outside national ID namespace, reserve-name screen"))

    with (RESULTS / "coverage_by_club_season.csv").open(encoding="utf-8-sig", newline="") as stream:
        coverage = {}
        for row in csv.DictReader(stream):
            if row["competition_id"] in leagues:
                key = (row["competition_id"], row["season"], row["club_id"])
                games_total, games_observed = int(row["game_rows"]), int(row["games_with_appearances"])
                if key in coverage or not 0 <= games_observed <= games_total or games_total == 0:
                    raise ValueError("Invalid audited club-season coverage")
                coverage[key] = 100 * games_observed >= 95 * games_total

    steps = [
        ("window", "Appearance date in frozen inclusive window"),
        ("match_join", "Matching game ID"),
        ("match_consistency", "Match-time club participated and match date and competition agree"),
        ("competition", "Frozen senior competitive allowlist"),
        ("player_identity", "Matching player profile with a nonblank name"),
        ("minutes", "Positive minutes under frozen parser"),
        ("club_identity", "Frozen selected club or screened outside club"),
    ]
    counts = Counter()
    evidence = {}
    league_evidence = defaultdict(set)
    quality = defaultdict(set)
    for source_row, row in enumerate(source_rows(archive, "appearances"), 2):
        counts["input"] += 1
        player, club = row["player_id"], row["player_club_id"]
        date, competition = row["date"], row["competition_id"]
        game = games.get(row["game_id"])
        conditions = (
            policy["start_date"] <= date <= policy["end_date"],
            game is not None,
            game is not None and date == game["date"] and competition == game["competition_id"]
            and club in (game["home_club_id"], game["away_club_id"]),
            competition in allowed,
            player in players and bool(players[player]["name"].strip()),
            SOURCE.positive_minutes(row["minutes_played"]),
            club in selected or club in outside_clubs,
        )
        for (stage, _), passes in zip(steps, conditions):
            if not passes:
                break
            counts[stage] += 1
        else:
            key = (player, club)
            counts["selected_appearances" if club in selected else "outside_appearances"] += 1
            evidence.setdefault(key, (source_row, row["game_id"], date, competition))
            if club in selected and competition in leagues:
                counts["league_appearances"] += 1
                league_evidence[player].add(club)
                has_coverage = coverage.get((competition, game["season"], club))
                if has_coverage is not None:
                    quality[key].add(has_coverage)

    previous = counts["input"]
    for stage, reason in steps:
        audit.append((stage, previous, counts[stage], reason))
        previous = counts[stage]
    audit.append(("unique_memberships", previous, len(evidence), "Collapse repeated player-club appearances"))
    audit.append(("selected_appearances", previous, counts["selected_appearances"], "Restrict to frozen clubs"))
    audit.append(("league_only", counts["selected_appearances"], counts["league_appearances"],
                  "Restrict to matches in the seven selected domestic top flights"))
    league_memberships = sum(map(len, league_evidence.values()))
    audit.append(("league_memberships", counts["league_appearances"], league_memberships,
                  "Collapse repeat league appearances into player-club memberships"))
    audit.append(("club_season_coverage_join", league_memberships, len(quality),
                  "League memberships with at least one match to the club-season coverage audit"))
    return evidence, league_evidence, quality, counts, players, clubs


def average_ranks(values):
    ranks = {}
    start = 1
    for value, count in sorted(Counter(values).items()):
        ranks[value] = start + (count - 1) / 2
        start += count
    return [ranks[value] for value in values]


def spearman(rows, field):
    x = [r[field] for r in rows]
    y = [r["pairs"] for r in rows]
    if len(set(x)) < 2 or len(set(y)) < 2:
        return None
    return statistics.correlation(average_ranks(x), average_ranks(y))


def scope_analysis(label, scope, careers, league, quality, names, players, audit):
    rows = []
    pair_rows = []
    pairs = Counter()
    for player in sorted(careers):
        selected = sorted(careers[player] & scope)
        if not selected:
            continue
        indicators = set().union(*(quality.get((player, club), set()) for club in selected))
        stratum = ("Some matched seasons below 95%" if False in indicators else
                   "All matched seasons at least 95%" if indicators else "No matched season")
        coverage = math.comb(len(selected), 2)
        league_pairs = math.comb(len(league.get(player, set()) & scope), 2)
        rows.append(dict(player=player, clubs=selected, pairs=coverage, total=len(careers[player]),
                         outside=len(careers[player])-len(selected), league_pairs=league_pairs, stratum=stratum))
        player_pairs = list(combinations(selected, 2))
        if len(player_pairs) != coverage:
            raise ValueError("Pair enumeration differs from ranking formula")
        pairs.update(player_pairs)
        pair_rows.extend((player, first, second) for first, second in player_pairs)

    candidates = sorted((r for r in rows if r["pairs"]), key=lambda r: (-r["pairs"], r["player"]))
    audit.append((label + "_comparison_population", len(careers), len(rows), "At least one selected club"))
    audit.append((label + "_ranking_population", len(rows), len(candidates), "At least two selected clubs"))
    ranks = {}
    for rank, row in enumerate(candidates, 1):
        ranks.setdefault(row["pairs"], rank)
    possible = math.comb(len(scope), 2)
    distribution = Counter(len(r["clubs"]) for r in rows)
    write_csv(RESULTS / f"{label}_score_distribution.csv", ("clubs", "pairs", "rank", "players"),
              ((k, math.comb(k, 2), ranks.get(math.comb(k, 2)), distribution[k]) for k in sorted(distribution, reverse=True)))
    write_csv(LOCAL / f"{label}_player_ranking.csv",
              ("rank", "player_id", "player_name", "selected_clubs", "pairs", "share_of_possible_pairs",
               "league_only_pairs", "selected_club_names"),
              ((ranks[r["pairs"]], r["player"], players[r["player"]]["name"], len(r["clubs"]), r["pairs"],
                r["pairs"] / possible, r["league_pairs"], ", ".join(names[c] for c in r["clubs"])) for r in candidates))
    write_csv(LOCAL / f"{label}_player_pairs.csv", ("player_id", "first_club_id", "second_club_id"), pair_rows)
    write_csv(RESULTS / f"{label}_club_pairs.csv", ("first_club", "second_club", "observed_players"),
              ((names[a], names[b], pairs[a, b]) for a, b in combinations(sorted(scope), 2)))
    max_pairs = candidates[0]["pairs"]
    max_league = max(r["league_pairs"] for r in rows)
    summary = dict(clubs=len(scope), possible_pairs=possible, covered_pairs=len(pairs), players=len(rows),
                   candidates=len(candidates), top_pairs=max_pairs,
                   top_clubs=len(candidates[0]["clubs"]), top_ties=sum(r["pairs"] == max_pairs for r in rows),
                   player_pair_total=len(pair_rows), league_only_top_pairs=max_league,
                   league_only_top_ties=sum(r["league_pairs"] == max_league for r in rows),
                   league_only_candidates=sum(r["league_pairs"] > 0 for r in rows),
                   players_with_pair_loss=sum(r["league_pairs"] < r["pairs"] for r in rows),
                   players_with_outside_clubs=sum(r["outside"] > 0 for r in rows))
    strata = {name: [r for r in rows if r["stratum"] == name] for name in sorted({r["stratum"] for r in rows})}
    groups = {"All players": rows, **strata}
    summary["correlations"] = {key: dict(players=len(group), total=spearman(group, "total"),
                                         outside=spearman(group, "outside")) for key, group in groups.items()}
    return summary, rows


def plot(scopes):
    drawing = Drawing(900, 660)
    ink = colors.HexColor("#172636")
    blue = colors.HexColor("#116783")
    drawing.add(String(24, 627, "Observed career variety and club-pair coverage", fontSize=20, fillColor=ink))
    drawing.add(String(24, 602, "Each dot groups players with identical counts. Area increases with the log of the group size.",
                       fontSize=11, fillColor=ink))
    for row_index, (title, rows) in enumerate(scopes):
        for column, (field, xlabel) in enumerate((("total", "All observed clubs"), ("outside", "Observed clubs outside scope"))):
            left, bottom = 72 + 440 * column, 355 - 265 * row_index
            width, height = 345, 160
            frequency = Counter((r[field], r["pairs"]) for r in rows)
            max_x, max_y = max(x for x, _ in frequency), max(y for _, y in frequency)
            drawing.add(String(left, bottom + height + 24, title, fontSize=12, fillColor=ink))
            drawing.add(String(left, bottom + height + 8, "Selected pairs", fontSize=9, fillColor=ink))
            for value in sorted({0, max_y // 3, 2 * max_y // 3, max_y}):
                y = bottom + height * value / max_y
                drawing.add(Line(left, y, left + width, y, strokeColor=colors.HexColor("#d5e0e5")))
                drawing.add(String(left - 8, y - 3, str(value), textAnchor="end", fontSize=9, fillColor=ink))
            for value in sorted({0, max_x // 3, 2 * max_x // 3, max_x}):
                x = left + width * value / max_x
                drawing.add(String(x, bottom - 19, str(value), textAnchor="middle", fontSize=9, fillColor=ink))
            for (x, y), count in frequency.most_common():
                drawing.add(Circle(left + width*x/max_x, bottom + height*y/max_y,
                                   math.sqrt(3 + 4*math.log2(count)), fillColor=blue,
                                   strokeColor=colors.white, strokeWidth=0.6))
            drawing.add(String(left + width/2, bottom - 38, xlabel, textAnchor="middle", fontSize=10, fillColor=ink))
    renderSVG.drawToFile(drawing, str(RESULTS / "club_combination_career_variety.svg"))


def report(summary):
    def coefficient(value):
        return "Undefined" if value is None else f"{value:+.3f}"

    lines = ["# Club-combination ranking and career variety", "",
             "Generated by `src/31_analyze_club_combinations.py`.", "",
             f"Inclusive evidence window **{summary['window'][0]} to {summary['window'][1]}**.", ""]
    for result in summary["scopes"].values():
        lines += [f"## {result['clubs']}-club scope", "",
                  f"**{result['top_pairs']} pairs** is the highest observed score, from {result['top_clubs']} clubs. "
                  f"{result['top_ties']} player(s) share first place. "
                  f"{result['candidates']:,} of {result['players']:,} observed players cover at least one pair. "
                  f"The group covers {result['covered_pairs']:,} of {result['possible_pairs']:,} possible pairs.", "",
                  "| Appearance coverage stratum | Players | Spearman ρ, total clubs | Spearman ρ, outside clubs |",
                  "|---|---:|---:|---:|"]
        for key, value in result["correlations"].items():
            lines.append(f"| {key} | {value['players']:,} | {coefficient(value['total'])} | {coefficient(value['outside'])} |")
        lines += ["", f"{result['players_with_outside_clubs']:,} players have at least one observed outside club. "
                  f"Restricting evidence to games in the seven domestic top flights gives a maximum of "
                  f"{result['league_only_top_pairs']} pairs ({result['league_only_top_ties']} tied at that maximum), with "
                  f"{result['league_only_candidates']:,} players covering pairs and "
                  f"{result['players_with_pair_loss']:,} losing at least one pair.", ""]
    primary = summary["scopes"]["primary"]["correlations"]["All players"]
    shortlist = summary["scopes"]["shortlist36"]["correlations"]["All players"]
    lines += ["## Interpretation and limitations", "",
              f"Total observed clubs have a positive association with pair coverage in both scopes (ρ = {coefficient(primary['total'])} and {coefficient(shortlist['total'])}). Pair coverage is mechanically determined by selected-club count, and total clubs include those same clubs. The outside-club comparison removes that overlap and shows little association (ρ = {coefficient(primary['outside'])} and {coefficient(shortlist['outside'])}). This gives weak support for the theory that variety beyond the selected group predicts useful answers. Both comparisons are descriptive and retain players with zero pairs.", "",
              "The correlations for the below-95% stratum are based on very few players and are unstable. Players in the no-match stratum have selected-club evidence in other competitions or lack a matching club-season row.", "",
              "Outside-club evidence uses the frozen competition allowlist, named club profiles and a reserve-name screen. The archive covers relatively few competitions outside the primary universe. Missing lower-tier, earlier or later spells can change a player's observed score. The quality monitor counts matches with any recorded appearance. A match with some appearance records may still have missing players. Career length, age and playing exposure can affect both quantities.", "",
              "The 36-club result uses the same dates and appearance rules as the primary result. Identifying rankings, enumerated player pairs and one evidence record per membership are kept in `results/local/`. Aggregate CSVs include club-pair counts and the input/reconciliation audit.", "",
              "A separate pass through the original CSV appearances reproduced the frozen index's exact player-club membership set and aggregate qualifying appearance count. Every player's pair score was checked by explicit pair enumeration. No model or network calls were made by the script.", ""]
    (RESULTS / "club_combination_analysis.md").write_text("\n".join(lines), encoding="utf-8")


def main():
    policy = load_json("eligibility_policy.json")
    shortlist = load_json("historical_scope36_policy.json")["clubs"]
    shortlist_ids = {club["id"] for club in shortlist}
    index = ROOT / "data/derived/career_index.sqlite"
    archive_path = ROOT / "data/raw/archive.zip"
    archive_hash = SOURCE.digest(archive_path)
    with closing(sqlite3.connect(index.as_uri() + "?mode=ro", uri=True)) as db:
        metadata = {k: json.loads(v) for k, v in db.execute("SELECT key,value FROM metadata")}
        names = dict(db.execute("SELECT club_id,name FROM clubs WHERE classification=?", (CONFIRMED,)))
        frozen_memberships = set(db.execute("SELECT player_id,club_id FROM memberships"))
    if (archive_hash != metadata["dataset_sha256"] or
            SOURCE.digest(ROOT / "eligibility_policy.json") != metadata["policy_sha256"] or
            SOURCE.digest(ROOT / "team_classification_overrides.json") != metadata["classification_sha256"]):
        raise ValueError("Frozen policy, team overrides or archive hash mismatch")
    if len(names) != metadata["clubs_confirmed"] or len(shortlist) != 36 or len(shortlist_ids) != 36 or not shortlist_ids <= names.keys():
        raise ValueError("Invalid frozen club universe or 36-club mapping")

    audit = []
    with zipfile.ZipFile(archive_path) as archive:
        evidence, leagues, quality, counts, players, clubs = read_evidence(archive, policy, names, audit)
    selected_memberships = {key for key in evidence if key[1] in names}
    if (selected_memberships != frozen_memberships or len(frozen_memberships) != metadata["memberships"] or
            counts["selected_appearances"] != metadata["eligible_appearance_rows"] or
            counts["input"] != metadata["source_appearance_rows"]):
        raise ValueError("Raw CSV evidence does not reconcile to the frozen index")
    audit.append(("frozen_membership_reconciliation", len(evidence), len(selected_memberships),
                  "Selected distinct memberships match the frozen index exactly"))
    audit.append(("outside_memberships", len(evidence), len(evidence) - len(selected_memberships),
                  "Count distinct evidenced memberships outside the frozen 240 clubs"))
    careers = defaultdict(set)
    for player, club in evidence:
        careers[player].add(club)
    LOCAL.mkdir(exist_ok=True)
    write_csv(LOCAL / "club_combination_membership_evidence.csv",
              ("player_id", "club_id", "club_name", "appearances_csv_record", "game_id", "match_date", "competition_id"),
              ((p, c, names[c] if c in names else clubs[c]["name"], *values) for (p, c), values in sorted(evidence.items())))
    scopes, scatter = {}, []
    for label, scope in (("primary", set(names)), ("shortlist36", shortlist_ids)):
        scopes[label], rows = scope_analysis(label, scope, careers, leagues, quality, names, players, audit)
        scatter.append((f"{len(scope)}-club scope", rows))
    summary = dict(window=[policy["start_date"], policy["end_date"]], scopes=scopes, audit_counts=dict(counts),
                   outside_memberships=len(evidence)-len(selected_memberships),
                   archive_sha256=archive_hash, career_index_sha256=SOURCE.digest(index),
                   shortlist_sha256=SOURCE.digest(ROOT / "historical_scope36_policy.json"),
                   coverage_sha256=SOURCE.digest(RESULTS / "coverage_by_club_season.csv"),
                   script_sha256=SOURCE.digest(Path(__file__)), python=platform.python_version(),
                   sqlite=sqlite3.sqlite_version, reportlab=reportlab_version, model_calls=0, random_seed=None)
    write_csv(RESULTS / "club_combination_audit.csv", ("stage", "before", "after", "reason"), audit)
    plot(scatter)
    report(summary)
    (RESULTS / "club_combination_analysis.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"scopes": scopes, "audit_counts": dict(counts)}, indent=2))


if __name__ == "__main__":
    main()

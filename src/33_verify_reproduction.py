"""Verify the installed career routes using aggregate development cases."""
import importlib


endpoint = importlib.import_module("24_ask_career_v2")


def verify(label, request, field, expected):
    result = endpoint.ask(request, write=False)
    if result[field] != expected:
        raise RuntimeError(f"{label}: expected {expected}, found {result[field]}")
    print(f"{label}: {result['route']}, {expected} observed matches")


def verify_rejection(label, request, message):
    try:
        endpoint.ask(request, write=False)
    except endpoint.CoverageError as error:
        if message not in str(error).lower():
            raise
        print(f"{label}: rejected")
    else:
        raise RuntimeError(f"{label} was accepted")


def main():
    verify("Modern Arsenal–Barcelona", {"clubs": ["Arsenal", "Barcelona"]},
           "total_observed_players", 7)
    verify("Reviewed historical coverage", {
        "clubs": ["Liverpool", "Chelsea"], "birth_year_from": 1970, "birth_year_to": 1979,
    }, "total_matching_players", 2)
    verify("Reviewed senior-national-team coverage", {
        "clubs": ["Manchester United"], "nation": "Argentina",
    }, "total_matching_players", 2)
    verify("Dataset-supported historical coverage", {
        "clubs": ["Chelsea", "Manchester City"], "birth_year_from": 1970,
        "birth_year_to": 1979, "evidence_mode": "dataset-supported",
    }, "total_matching_players", 3)
    verify("Modern PP-B01", {"clubs": ["Chelsea", "Atlético Madrid"]},
           "total_observed_players", 10)
    verify("Modern PP-B02", {"clubs": ["Tottenham Hotspur", "Real Madrid"]},
           "total_observed_players", 2)
    verify("Reviewed historical PP-B03", {
        "clubs": ["Barcelona", "Inter Milan"], "birth_year_from": 1970, "birth_year_to": 1979,
    }, "total_matching_players", 0)
    verify("Reviewed senior-nation PP-B04", {
        "clubs": ["Liverpool"], "nation": "Senegal",
    }, "total_matching_players", 0)
    verify_rejection("Ambiguous senior national team", {
        "clubs": ["Tottenham Hotspur"], "nation": "British",
    }, "ambiguous")
    verify_rejection("Exact historical match dates", {
        "clubs": ["Bayern Munich", "Borussia Dortmund"], "birth_year_from": 1970,
        "birth_year_to": 1979, "start_date": "1990-01-01",
    }, "exact appearance-date")


if __name__ == "__main__":
    main()

"""Check a dated snapshot against a published sheet.

The region prints its own points table several times a season. Those numbers are a free
correctness test: rate the same date and every team should land on the same two decimals.
Nothing here feeds the pipeline; it only reports.

    python3 tools/check_snapshot.py --expect data/expectations/2026-10-23-football-6B.json
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rating.build import load_alignment, load_games, load_json
from rating.engine import rate


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expect", required=True)
    parser.add_argument("--games", default=None)
    parser.add_argument("--alignment", nargs="+", default=None)
    parser.add_argument("--rules", default=None)
    parser.add_argument("--tolerance", type=float, default=0.005)
    args = parser.parse_args(argv)

    with open(args.expect, encoding="utf-8") as fh:
        expected = json.load(fh)
    season, sport, region = expected["season"], expected["sport"], expected["region"]
    as_of = expected["as_of"]

    games = args.games or "data/games/%s/%s.ndjson" % (season, sport)
    alignment = args.alignment or [
        "data/alignment/%s.json" % season,
        "data/alignment/%s-scraped.json" % season,
    ]
    rules = args.rules or "data/rules/%s/%s/%s.json" % (season, sport, region)

    ratings = rate(load_games(games), load_alignment(alignment), load_json(rules), as_of)
    actual = {team["id"]: team["rating"] for team in ratings["teams"]}

    problems = []
    for team_id, want in sorted(expected["ratings"].items(), key=lambda kv: -kv[1]):
        got = actual.get(team_id)
        if got is None:
            problems.append("%-22s expected %.2f, team not rated" % (team_id, want))
        elif abs(float(got) - want) > args.tolerance:
            problems.append("%-22s expected %.2f, got %.2f" % (team_id, want, float(got)))

    print("%s %s %s as of %s: %d/%d teams match" % (
        season, sport, region, as_of,
        len(expected["ratings"]) - len(problems), len(expected["ratings"]),
    ))
    for line in problems:
        print("  " + line)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())

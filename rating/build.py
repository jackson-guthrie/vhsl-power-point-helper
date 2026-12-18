"""Build ratings JSON from committed games + alignment + rule."""

import argparse
import json
import os
import sys

from ingest.load import attach_coords, attach_mascots, load_alignment
from rating.engine import rate

DEFAULTS = {
    "alignment": "data/alignment/2024-25.json",
    "rules": "data/rules/2024-25/baseball/6B.json",
    "games": "data/games/2024-25/baseball.ndjson",
    "out": "data/ratings/2024-25/baseball/6B.json",
}


def load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def load_games(path):
    games = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                games.append(json.loads(line))
    return games


def check(ratings):
    """The published numbers must be reproducible from their own breakdown."""
    problems = []
    for team in ratings["teams"]:
        if team["rating"] is None:
            if team["breakdown"]:
                problems.append("%s: no rating but games present" % team["name"])
            continue
        if ratings["rule"].get("family") == "rpi":
            # RPI has no point total to reconcile; the weight sum is the thing to check.
            weights = ratings["rule"].get("weights", {})
            if round(sum(weights.values()), 6) != 1.0:
                problems.append("%s: RPI weights do not sum to 1" % team["name"])
            continue
        total = sum(row["points"] for row in team["breakdown"])
        if total != team["total_points"]:
            problems.append(
                "%s: breakdown sums to %s but total_points is %s"
                % (team["name"], total, team["total_points"])
            )
        if len(team["breakdown"]) != team["games_counted"]:
            problems.append("%s: breakdown length != games_counted" % team["name"])
    if problems:
        raise ValueError("; ".join(problems))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--alignment", nargs="+", default=[DEFAULTS["alignment"]])
    for name, default in DEFAULTS.items():
        if name != "alignment":
            parser.add_argument("--" + name, default=default)
    parser.add_argument(
        "--demo", action="store_true", help="stamp the output as demo data so the page labels it"
    )
    parser.add_argument("--as-of", default=None, help="rate only games on or before YYYY-MM-DD")
    args = parser.parse_args(argv)

    ratings = rate(
        load_games(args.games),
        attach_coords(attach_mascots(load_alignment(args.alignment), load_json(args.rules)["season"])),
        load_json(args.rules),
        args.as_of,
    )
    check(ratings)

    # A region with a handful of games produces a table sorted by who happened to have two
    # results, which is worse than no table. Ship it only when most teams have a season.
    played = sorted(team["games_counted"] for team in ratings["teams"])
    median = played[len(played) // 2] if played else 0
    floor = ratings["rule"].get("min_median_games") or (
        (ratings["rule"].get("counted_games_limit") or 10) - 2
    )
    if median < floor:
        # Publish the slice with no table, so the page can say why it is empty instead of the
        # region simply vanishing from the picker.
        games_seen = ratings["games_counted"]
        members = ratings["member_teams"]
        ratings["teams"] = []
        ratings["rated_teams"] = 0
        ratings["rule"]["coverage"] = {
            "status": "insufficient",
            "median_games": median,
            "need": floor,
            "games_seen": games_seen,
            "member_teams": members,
        }
        print(
            "no table for %s: median team has %d games (need %d); %d games collected"
            % (ratings["region"], median, floor, games_seen)
        )
    if args.demo:
        ratings["demo"] = True

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(ratings, fh, indent=2, ensure_ascii=False, default=float)
        fh.write("\n")

    print(
        "rated %d of %d %s teams from %d games (as of %s)"
        % (
            ratings["rated_teams"],
            ratings["member_teams"],
            ratings["region"],
            ratings["games_counted"],
            ratings["as_of"],
        )
    )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ValueError as exc:
        print("rating failed: %s" % exc, file=sys.stderr)
        sys.exit(1)

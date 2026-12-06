"""Push the built ratings and games into Supabase.

The static files stay the source of truth for a build; this mirrors them into Postgres so the
site can read one document per slice over HTTPS and so the games are queryable. Writes use the
service role key, which must never reach the browser.

    SUPABASE_URL=https://xxxx.supabase.co SUPABASE_SERVICE_KEY=... python3 publish_supabase.py
    python3 publish_supabase.py --dry-run        # show what would be sent
"""

import argparse
import glob
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request


def collect(source="data/ratings", games_source="data/games"):
    """[(slice_row, [team_rows]), ...] and [game_rows] from the built files."""
    slices = []
    for path in sorted(glob.glob(os.path.join(source, "**", "*.json"), recursive=True)):
        with open(path, encoding="utf-8") as fh:
            ratings = json.load(fh)
        teams = [
            {
                "season": ratings["season"],
                "sport": ratings["sport"],
                "region": ratings["region"],
                "team_id": team["id"],
                "name": team["name"],
                "class": team.get("class"),
                "district": team.get("district"),
                "rating": team.get("rating"),
                "rank": team.get("rank"),
                "payload": team,
            }
            for team in ratings["teams"]
        ]
        slices.append(
            (
                {
                    "season": ratings["season"],
                    "sport": ratings["sport"],
                    "region": ratings["region"],
                    "as_of": ratings.get("as_of"),
                    "rated_teams": ratings["rated_teams"],
                    "member_teams": ratings["member_teams"],
                    "games_counted": ratings["games_counted"],
                    "demo": bool(ratings.get("demo")),
                    "rule": ratings["rule"],
                },
                teams,
            )
        )

    # A rule file with no results yet is still a slice the menus should offer, so the page can
    # say "no results" instead of pretending the sport does not exist.
    built = {(row["season"], row["sport"], row["region"]) for row, _ in slices}
    for path in sorted(glob.glob("data/rules/*/*/*.json")):
        with open(path, encoding="utf-8") as fh:
            rule = json.load(fh)
        key = (rule["season"], rule["sport"], rule["region"])
        if key in built:
            continue
        slices.append(
            (
                {
                    "season": rule["season"],
                    "sport": rule["sport"],
                    "region": rule["region"],
                    "as_of": None,
                    "rated_teams": 0,
                    "member_teams": 0,
                    "games_counted": 0,
                    "demo": False,
                    # A slice with no results still has to say why, or the page shows nothing.
                    "rule": dict(
                        rule,
                        coverage={
                            "status": "no_games",
                            "games_seen": 0,
                            "member_teams": 0,
                            "need": (rule.get("counted_games_limit") or 10) - 2,
                        },
                    ),
                },
                [],
            )
        )

    games = []
    for path in sorted(glob.glob(os.path.join(games_source, "*", "*.ndjson"))):
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                game = json.loads(line)
                games.append(
                    {
                        "season": game["season"],
                        "sport": game["sport"],
                        "game_id": game["id"],
                        "played_on": game["date"],
                        "level": game.get("level", "varsity"),
                        "home_school": game["home"],
                        "away_school": game["away"],
                        "home_score": game["home_score"],
                        "away_score": game["away_score"],
                        "status": game["status"],
                        "is_district": bool(game.get("is_district")),
                        "source": game.get("source"),
                        "source_url": game.get("source_url"),
                    }
                )
    return slices, games


def request(url, key, method, table, params=None, body=None, prefer=None):
    query = ("?" + urllib.parse.urlencode(params)) if params else ""
    data = json.dumps(body).encode() if body is not None else None
    headers = {
        "apikey": key,
        "Authorization": "Bearer " + key,
        "Content-Type": "application/json",
    }
    if prefer:
        headers["Prefer"] = prefer
    req = urllib.request.Request("%s/rest/v1/%s%s" % (url.rstrip("/"), table, query),
                                 data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as response:
            return response.status, response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        raise SystemExit(
            "%s %s failed: %s\n%s"
            % (method, table, error.code, error.read().decode("utf-8", "replace")[:800])
        ) from error


def publish(url, key, slices, games):
    # A slice we no longer produce has to disappear, or a retired region lingers forever.
    for season, sport in {(s["season"], s["sport"]) for s, _ in slices}:
        keep = ",".join(sorted({s["region"] for s, _ in slices
                                if s["season"] == season and s["sport"] == sport}))
        request(url, key, "DELETE", "slices",
                {"season": "eq." + season, "sport": "eq." + sport, "region": "not.in.(%s)" % keep})

    # Replace rather than merge: a team that dropped out of the region must not linger.
    for season, sport, region in {(s["season"], s["sport"], s["region"]) for s, _ in slices}:
        request(url, key, "DELETE", "teams",
                {"season": "eq." + season, "sport": "eq." + sport, "region": "eq." + region})

    for season, sport in {(g["season"], g["sport"]) for g in games}:
        request(url, key, "DELETE", "games",
                {"season": "eq." + season, "sport": "eq." + sport})

    for row, _ in slices:
        request(url, key, "POST", "slices", {"on_conflict": "season,sport,region"}, [row],
                prefer="resolution=merge-duplicates,return=minimal")
    for _, teams in slices:
        if teams:
            request(url, key, "POST", "teams", None, teams, prefer="return=minimal")
    if games:
        request(url, key, "POST", "games", None, games, prefer="return=minimal")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=os.environ.get("SUPABASE_URL"))
    parser.add_argument("--key", default=os.environ.get("SUPABASE_SERVICE_KEY"))
    parser.add_argument("--ratings", default="data/ratings")
    parser.add_argument("--games", default="data/games")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    slices, games = collect(args.ratings, args.games)
    if not slices:
        print("nothing to publish: no ratings under %s" % args.ratings, file=sys.stderr)
        return 1
    print(
        "publishing %d slice(s), %d team row(s), %d game(s)"
        % (len(slices), sum(len(teams) for _, teams in slices), len(games))
    )

    if args.dry_run:
        print(json.dumps({"slice": slices[0][0], "team": slices[0][1][0], "game": games[0]},
                         indent=2)[:1200])
        return 0

    if not (args.url and args.key):
        print("set SUPABASE_URL and SUPABASE_SERVICE_KEY", file=sys.stderr)
        return 1

    publish(args.url, args.key, slices, games)
    print("published to %s" % args.url)
    return 0


if __name__ == "__main__":
    sys.exit(main())

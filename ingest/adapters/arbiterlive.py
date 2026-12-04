"""Read football results from ArbiterLive team pages into `raw/arbiterlive.csv`.

Ids come from `data/arbiter/<season>-teams.json` (see `tools/resolve_teams.py`); nothing is
searched for here. The page carries three kinds of row and only one is a countable game:

- `result_W"> W 40-23` with type `L` (league) or `N` (non-league) -> a real game
- type `T` (trial/scrimmage), often `T 0-0` -> not a game; excluded
- no score at all -> a fixture that was never played; excluded

That type column is the thing the ten-game cap was approximating, so it is worth reading
where it is available.

    python3 -m ingest.adapters.arbiterlive --season 2026-27
"""

import argparse
import csv
import json
import os
import re
import time
import urllib.request

BASE = "https://www.arbiterlive.com"
UA = (
    "vhsl-power-point-helper/0.1 (one-time team id resolution; contact: "
    "https://www.linkedin.com/in/jacksonguthrie/)"
)
HEADER = [
    "date", "sport", "season", "level", "home_school", "away_school",
    "home_score", "away_score", "status", "source", "source_url",
]
SUFFIXES = (
    "senior high school", "high school", "secondary school", "sr high", "school",
    "varsity football", "- varsity", "secondary",
)

# A couple of opponents are named differently by the two sources; keep the mapping tiny
# and explicit rather than guessing at fuzzy matches.
ALIASES = {"johnlewis": "johnrlewis"}
MONTHS = {
    "Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5, "Jun": 6,
    "Jul": 7, "Aug": 8, "Sep": 9, "Oct": 10, "Nov": 11, "Dec": 12,
}


def slugify(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def norm(name):
    text = (name or "").lower()
    for suffix in SUFFIXES:
        text = text.replace(suffix, " ")
    return re.sub(r"[^a-z0-9]", "", text)


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(request, timeout=25) as response:
        return response.read().decode("utf-8", "replace")


def parse_rows(html, start_year):
    """[(date, is_home, opponent, score_for, score_against)] for countable games only."""
    body = html[html.find('id="gameContent"'):]
    games = []
    for block in body.split('data-gameid="')[1:]:
        # The result letter and the score live in sibling divs, not one string.
        result = re.search(r'class="result_([A-Za-z]*)"[^>]*>\s*([A-Za-z]*)\s*</div>', block)
        score = re.search(r"</div>\s*<div>\s*(\d+)\s*-\s*(\d+)\s*</div>", block)
        if not score or not result or result.group(2) not in ("W", "L", "T"):
            continue  # never played: no result and no score
        team_score, opponent_score = int(score.group(1)), int(score.group(2))
        # VHSL football plays overtime, so a completed game cannot end 0-0. Arbiter records
        # scrimmages as `T 0-0`; they are not games and must not reach the divisor.
        if team_score + opponent_score == 0:
            continue
        when = re.search(r"<td class=\"gameRow\">\s*(\w{3})\s+(\w{3})\s+(\d+)", block)
        opponent = re.search(r"<span>([A-Z][^<]{2,60})</span>", block)
        if not (when and opponent):
            continue
        month = MONTHS.get(when.group(2))
        year = start_year if month and month >= 7 else start_year + 1
        games.append(
            (
                "%d-%02d-%02d" % (year, month, int(when.group(3))),
                'open_400_13px">@<' not in block,
                opponent.group(1).strip(),
                team_score,
                opponent_score,
            )
        )
    return games


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--season", default="2026-27")
    parser.add_argument("--teams", default=None)
    parser.add_argument("--alignment", nargs="+", default=None)
    parser.add_argument("--inbox", default="data/inbox/football")
    parser.add_argument("--limit", type=int, default=40)
    parser.add_argument(
        "--alignment-out",
        default=None,
        help="where to register opponents outside coverage; defaults to <season>-scraped.json",
    )
    args = parser.parse_args(argv)

    season_path = args.teams or "data/arbiter/%s-teams.json" % args.season
    alignment_paths = args.alignment or [
        "data/alignment/%s.json" % args.season,
        "data/alignment/%s-scraped.json" % args.season,
    ]
    start_year = int(args.season.split("-")[0])

    with open(season_path, encoding="utf-8") as fh:
        resolved = json.load(fh)["resolved"]

    index = {}
    for path in alignment_paths:
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as fh:
            for school in json.load(fh)["schools"]:
                index[norm(school["name"])] = school["id"]
                index[norm(school["id"])] = school["id"]
                for alias in school.get("aliases", []):
                    index.setdefault(norm(alias), school["id"])

    alignment_out = args.alignment_out or "data/alignment/%s-scraped.json" % args.season
    known_ids, new_schools = set(), []
    if os.path.exists(alignment_out):
        with open(alignment_out, encoding="utf-8") as fh:
            known_ids = {school["id"] for school in json.load(fh)["schools"]}

    def register(school_id, name, why):
        """A school we have results for but no class for: enough to keep its games."""
        if school_id in known_ids:
            return
        known_ids.add(school_id)
        new_schools.append(
            {"id": school_id, "name": name, "class": None, "region": None,
             "district": None, "aliases": [], "note": why}
        )

    rows, unresolved, fetched = {}, set(), 0
    for entry in resolved[: args.limit]:
        team_id = entry.get("football_varsity_team_id")
        if not team_id:
            continue
        html = fetch("%s/Teams/Schedule/%s" % (BASE, team_id))
        fetched += 1
        time.sleep(1.0)
        for date, is_home, opponent, team_score, opponent_score in parse_rows(html, start_year):
            other = index.get(norm(opponent)) or index.get(ALIASES.get(norm(opponent), ""))
            if not other:
                # Outside the region: keep the game, mark the school as unresolved so its
                # own record is never mistaken for a complete one.
                other = slugify(opponent)
                index[norm(opponent)] = other
                register(other, opponent, "outside region coverage; its own record is unknown")
                unresolved.add(opponent)
            home = entry["school"] if is_home else other
            away = other if is_home else entry["school"]
            home_score = team_score if is_home else opponent_score
            away_score = opponent_score if is_home else team_score
            rows[(date, home, away)] = {
                "date": date,
                "sport": "football",
                "season": args.season,
                "level": "varsity",
                "home_school": home,
                "away_school": away,
                "home_score": home_score,
                "away_score": away_score,
                "status": "final",
                "source": "arbiterlive",
                "source_url": "%s/Teams/Schedule/%s" % (BASE, team_id),
            }

    raw_dir = os.path.join(args.inbox, "raw")
    os.makedirs(raw_dir, exist_ok=True)
    out = os.path.join(raw_dir, "arbiterlive.csv")
    with open(out, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=HEADER)
        writer.writeheader()
        for key in sorted(rows):
            writer.writerow(rows[key])

    # A team whose page we crawled needs an entry of its own, or its games have no home.
    for entry in resolved[: args.limit]:
        if entry.get("football_varsity_team_id"):
            register(
                entry["school"],
                entry.get("arbiter_name") or entry["school"],
                "crawled for results; class and region not established",
            )
    if new_schools:
        payload = {"season": args.season, "sport": "football", "schools": []}
        if os.path.exists(alignment_out):
            with open(alignment_out, encoding="utf-8") as fh:
                payload = json.load(fh)
        payload["schools"].extend(new_schools)
        with open(alignment_out, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2)
            fh.write("\n")

    print("read %d team pages, wrote %d games to %s" % (fetched, len(rows), out))
    if new_schools:
        print("registered %d schools in %s" % (len(new_schools), alignment_out))
    if unresolved:
        print("unmatched opponents (%d): %s" % (len(unresolved), ", ".join(sorted(unresolved)[:12])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

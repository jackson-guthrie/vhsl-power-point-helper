"""Read football results from ArbiterLive team pages into `raw/arbiterlive.csv`.

Ids come from `data/arbiter/<season>-teams.json` (see `tools/resolve_teams.py`). A name that
is not in the region is looked up and crawled once, because its wins are rider points for the
region team that played it; it is recorded in `data/schools/`, never in the alignment, so it
cannot become a region member. The page carries three kinds of row and only one is countable:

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
import urllib.parse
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

# sport slug -> (section on the school page, varsity label within it)
SPORTS = {
    "football": ("Football", "boys varsity"),
    "boys-basketball": ("Basketball", "boys varsity"),
    "girls-basketball": ("Basketball", "girls varsity"),
}
PLACEHOLDERS = {"", "tba", "tbd"}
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
    """No private door: every request goes through the one permission gate."""
    from ingest.permissions import fetch as gated_fetch, load_sources

    source = next(s for s in load_sources() if s["name"] == "arbiterlive")
    return gated_fetch(url, source)


def search_schools(term):
    """[(entity_id, label)] from the public school search."""
    url = "%s/School/Search?searchString=%s" % (BASE, urllib.parse.quote(term))
    request = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(request, timeout=25) as response:
        html = response.read().decode("utf-8", "replace")
    time.sleep(1.0)
    found = []
    for match in re.finditer(r'href="/School/(\d+)"[^>]*>(.*?)</a>', html, re.S):
        label = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", match.group(2))).strip()
        found.append((match.group(1), label))
    return found


def varsity_team(entity_id, section="Football", want="boys varsity"):
    """(display name, varsity team id for that sport) from a school page, or (name, None)."""
    request = urllib.request.Request(
        "%s/Teams?entityId=%s" % (BASE, entity_id), headers={"User-Agent": UA}
    )
    with urllib.request.urlopen(request, timeout=25) as response:
        html = response.read().decode("utf-8", "replace")
    time.sleep(1.0)
    heading = re.search(r"<h1[^>]*>\s*([^<]+?)\s*</h1>", html)
    name = heading.group(1).strip() if heading else ""
    for block in html.split('<div class="sportBox">')[1:]:
        sport = re.search(r"<h3>\s*([^<]+?)\s*<", block)
        if not sport or sport.group(1).strip().lower() != section.lower():
            continue
        for team_id, label in re.findall(
            r'data-teamid="(\d+)"[^>]*>\s*<a[^>]*>\s*([^<]+)', block
        ):
            if label.strip().lower().startswith(want):
                return name, team_id
    return name, None


def team_id_for(entry, section, want):
    """Varsity team id for a sport, from the resolved team map or the old football key."""
    for label, team_id in (entry.get("teams") or {}).get(section, {}).items():
        if label.strip().lower() == want:
            return team_id
    if section == "Football":
        return entry.get("football_varsity_team_id")
    return None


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
    parser.add_argument("--sport", default="football", choices=sorted(SPORTS))
    parser.add_argument("--teams", default=None)
    parser.add_argument("--alignment", nargs="+", default=None)
    parser.add_argument("--inbox", default=None)
    parser.add_argument("--limit", type=int, default=40)
    parser.add_argument("--max-opponents", type=int, default=25, help="opponent pages to chase")
    parser.add_argument(
        "--schools-out",
        default=None,
        help="identity registry for every school seen; defaults to data/schools/<season>.json",
    )
    args = parser.parse_args(argv)

    args.inbox = args.inbox or "data/inbox/%s" % args.sport
    section, want = SPORTS[args.sport]
    season_path = args.teams or "data/arbiter/%s-teams.json" % args.season
    schools_out = args.schools_out or "data/schools/%s.json" % args.season
    # Membership comes from VHSL, identity from everyone we have ever seen. Keeping them in
    # separate files is what stops an opponent from becoming a region member by accident.
    alignment_paths = args.alignment or ["data/alignment/%s.json" % args.season]
    registry_paths = ([] if schools_out in alignment_paths else [schools_out])
    start_year = int(args.season.split("-")[0])

    with open(season_path, encoding="utf-8") as fh:
        resolved = json.load(fh)["resolved"]

    index = {}
    for path in alignment_paths + registry_paths:
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as fh:
            for school in json.load(fh)["schools"]:
                index[norm(school["name"])] = school["id"]
                index[norm(school["id"])] = school["id"]
                for alias in school.get("aliases", []):
                    index.setdefault(norm(alias), school["id"])

    payload = {"season": args.season, "sport": args.sport, "schools": []}
    if os.path.exists(schools_out):
        with open(schools_out, encoding="utf-8") as fh:
            payload = json.load(fh)
    by_id = {school["id"]: school for school in payload["schools"]}
    added = 0

    def register(school_id, name, why, arbiter=None):
        """Note a school we have games for. No region: membership is VHSL's to define."""
        nonlocal added
        school = by_id.get(school_id)
        if school is None:
            added += 1
            school = {"id": school_id, "name": name, "class": None, "region": None,
                      "district": None, "aliases": [], "note": why, "arbiter": None}
            by_id[school_id] = school
            payload["schools"].append(school)
        if arbiter and not school.get("arbiter"):
            school["arbiter"] = arbiter
        return school

    rows, unresolved, crawled, fetched = {}, set(), set(), 0

    def absorb(team_id, school_id):
        """Read one team page into `rows`, noting any opponent we have never seen."""
        nonlocal fetched
        fetched += 1
        try:
            html = fetch("%s/Teams/Schedule/%s" % (BASE, team_id))
        except Exception as error:                      # an outage is not a reason to wipe data
            print("  skip %-12s %s" % (team_id, error))
            return
        time.sleep(1.0)
        for date, is_home, opponent, team_score, opponent_score in parse_rows(html, start_year):
            if norm(opponent) in PLACEHOLDERS:
                continue  # an opponent that was never named is not a game we can price
            other = index.get(norm(opponent)) or index.get(ALIASES.get(norm(opponent), ""))
            if not other:
                other = slugify(opponent)
                index[norm(opponent)] = other
                register(other, opponent, "opponent: record not fetched yet")
            home = school_id if is_home else other
            away = other if is_home else school_id
            rows[(date, home, away)] = {
                "date": date,
                "sport": args.sport,
                "season": args.season,
                "level": "varsity",
                "home_school": home,
                "away_school": away,
                "home_score": team_score if is_home else opponent_score,
                "away_score": opponent_score if is_home else team_score,
                "status": "final",
                "source": "arbiterlive",
                "source_url": "%s/Teams/Schedule/%s" % (BASE, team_id),
            }

    for entry in resolved[: args.limit]:
        team_id = team_id_for(entry, section, want)
        if team_id:
            absorb(team_id, entry["school"])
            crawled.add(entry["school"])

    # One hop, derived from the games rather than stored: the opponents of a region member
    # are the schools whose records we need, because their wins are rider points. Anyone
    # further out is named so the game has a home, but never crawled.
    member_ids = set()
    for path in alignment_paths:
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                member_ids |= {school["id"] for school in json.load(fh)["schools"]}

    first_hop = sorted(
        ({row["home_school"] for row in rows.values() if row["away_school"] in member_ids}
         | {row["away_school"] for row in rows.values() if row["home_school"] in member_ids})
        - member_ids
    )

    chased = 0
    for school_id in first_hop:
        if chased >= args.max_opponents:
            break
        if school_id in crawled:
            continue  # already read in the first pass
        school = by_id.get(school_id)
        if school is None or school.get("class"):
            continue  # another source already carries their results
        if not school.get("arbiter"):
            hits = [
                hit for hit in search_schools(school["name"]) if norm(hit[1]) == norm(school["name"])
            ]
            entity_id = hits[0][0] if len(hits) == 1 else None
            display, team_id = (
                varsity_team(entity_id, section, want) if entity_id else ("", None)
            )
            if not team_id:
                unresolved.add(school["name"])
                continue
            school["arbiter"] = {"entity_id": entity_id, "team_id": team_id}
            school["note"] = "opponent of a region team: crawled for its own record"
        absorb(school["arbiter"]["team_id"], school_id)
        chased += 1

    if not rows:
        print("source returned nothing (down or blocked); keeping the cached CSV")
        return 0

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
        team_id = team_id_for(entry, section, want)
        if team_id:
            register(
                entry["school"],
                entry.get("arbiter_name") or entry["school"],
                "region team; crawled for results",
                arbiter={"entity_id": entry.get("entity_id"), "team_id": team_id},
            )

    os.makedirs(os.path.dirname(schools_out) or ".", exist_ok=True)
    with open(schools_out, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)
        fh.write("\n")

    print("read %d team pages, wrote %d games to %s" % (fetched, len(rows), out))
    print("schools: %d known (%d new), %d opponent pages chased"
          % (len(payload["schools"]), added, chased))
    if unresolved:
        print("unresolved opponents (%d): %s" % (len(unresolved), ", ".join(sorted(unresolved)[:8])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

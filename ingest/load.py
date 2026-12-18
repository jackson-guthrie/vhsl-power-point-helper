"""Load hand-entered results from data/inbox/*.csv into data/games/*.ndjson.

The only door data comes in through.
Everything is validated up front and every problem is reported at once, because the
person on the other end is typing scores into a spreadsheet and wants one list of fixes.
"""

import argparse
import csv
import glob
import json
import os
import re
import sys

# A spreadsheet does not use our column names, so only the five fields that cannot be
# inferred are required; everything else gets a default.
REQUIRED = ["date", "home_school", "away_school", "home_score", "away_score"]
DEFAULTS = {"status": "final", "source": "import", "level": "varsity", "source_url": ""}
STATUSES = ("final", "forfeit", "canceled", "postponed")

ALIASES = {
    "date": {"date", "game date", "date played", "played", "date of contest"},
    "sport": {"sport", "activity"},
    "season": {"season", "school year"},
    "level": {"level", "team level", "division"},
    "home_school": {"home school", "home team", "home", "host", "host school"},
    "away_school": {
        "away school",
        "away team",
        "away",
        "visitor",
        "visitor team",
        "visiting team",
    },
    "home_score": {"home score", "home team score", "home runs", "home goals", "home points"},
    "away_score": {
        "away score",
        "away team score",
        "away runs",
        "away goals",
        "away points",
        "visitor score",
        "visiting team score",
    },
    "status": {"status", "game status"},
    "source": {"source", "reported by", "report"},
    "source_url": {"source url", "url", "link"},
}


def normalize_header(name):
    return re.sub(r"[^a-z0-9]+", " ", (name or "").strip().lower()).strip()


_FIELD_FOR_HEADER = {
    normalize_header(alias): field for field, aliases in ALIASES.items() for alias in aliases
}


def canonicalize(row):
    """Map whatever headers the export used onto our field names; ignore the rest."""
    out = {}
    for key, value in row.items():
        field = _FIELD_FOR_HEADER.get(normalize_header(key))
        if field:
            out[field] = value
    return out


def load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def load_alignment(paths):
    """Merge identity files, first file winning.

    Every file but the last is VHSL alignment: those carry region and district, and they alone
    decide membership. The last file is the schools registry, which knows everyone we have games
    for; its region and district are dropped on load, so an opponent can never become a region
    member by being scraped. Its class survives, because non-district points are priced by the
    opponent's class.
    """
    schools, seen = [], set()
    # Every file except the last is alignment (membership); the last is the registry, whose
    # region and district are dropped. Adding a region means adding a file before it.
    trusted = len(paths) - 1
    for position, path in enumerate(paths):
        for school in load_json(path)["schools"]:
            if school["id"] in seen:
                continue
            seen.add(school["id"])
            if position >= trusted:
                school = dict(school, region=None, district=None)
            schools.append(school)
    return {"schools": schools}


def mascot_for(entries, season):
    """The name a school used in that season; entries are dated ranges, newest last."""
    for entry in reversed(entries or []):
        if entry["from"] <= season and (entry["to"] is None or season < entry["to"]):
            return entry["mascot"]
    return None


def attach_mascots(alignment, season, path="data/schools/mascots.json"):
    """Mascots change, so each school carries the one in force for the season being built."""
    if not os.path.exists(path):
        return alignment
    entries = load_json(path).get("schools", {})
    for school in alignment["schools"]:
        school["mascot"] = mascot_for(entries.get(school["id"]), season)
    return alignment


def attach_coords(alignment, path="data/schools/coordinates.json"):
    """Coordinates are identity, like mascots: one shared file keyed by school id."""
    if not os.path.exists(path):
        return alignment
    points = load_json(path).get("schools", {})
    for school in alignment["schools"]:
        point = points.get(school["id"])
        if point:
            school["lat"], school["lon"] = point["lat"], point["lon"]
    return alignment


def name_index(alignment):
    index = {}
    for school in alignment["schools"]:
        for name in [school["name"], school["id"]] + school.get("aliases", []):
            index[name.strip().casefold()] = school
    return index


def read_inbox(path):
    """[(filename, line_number, row), ...] for every non-blank row in every CSV."""
    rows = []
    for filename in sorted(glob.glob(os.path.join(path, "*.csv"))):
        with open(filename, newline="", encoding="utf-8-sig") as fh:
            for line, row in enumerate(csv.DictReader(fh), start=2):
                if any((value or "").strip() for value in row.values()):
                    rows.append((os.path.basename(filename), line, row))
    return rows


def build_games(rows, alignment, rule, alignment_path="data/alignment/2024-25.json"):
    alignment = attach_mascots(alignment, rule["season"])
    index = name_index(alignment)

    def school(value):
        return index.get((value or "").strip().casefold())

    problems = []
    games = []
    seen = set()
    for source_file, line, raw in rows:
        where = "%s line %d" % (source_file, line)
        row = canonicalize(raw)
        for field in ("sport", "season"):
            if not (row.get(field) or "").strip():
                row[field] = rule[field]
        for field, default in DEFAULTS.items():
            if not (row.get(field) or "").strip():
                row[field] = default
        missing = [field for field in REQUIRED if not (row.get(field) or "").strip()]
        if missing:
            problems.append("%s: missing %s" % (where, ", ".join(missing)))
            continue

        home, away = school(row["home_school"]), school(row["away_school"])
        for value, found in ((row["home_school"], home), (row["away_school"], away)):
            if found is None:
                problems.append(
                    "%s: unknown school %r - add it to %s"
                    % (where, value, alignment_path)
                )
        if home is None or away is None:
            continue
        if home["id"] == away["id"]:
            problems.append("%s: %s cannot play itself" % (where, home["name"]))
            continue
        if row["status"] not in STATUSES:
            problems.append(
                "%s: status %r not one of %s" % (where, row["status"], ", ".join(STATUSES))
            )
            continue
        if row["sport"].strip().lower() != rule["sport"]:
            problems.append(
                "%s: sport %r does not match the rule sport %r"
                % (where, row["sport"], rule["sport"])
            )
            continue
        if row["season"].strip() != rule["season"]:
            problems.append(
                "%s: season %r does not match the rule season %r"
                % (where, row["season"], rule["season"])
            )
            continue
        if row["level"].strip().lower() != "varsity":
            problems.append("%s: only varsity games are loaded" % where)
            continue
        try:
            home_score, away_score = int(row["home_score"]), int(row["away_score"])
        except ValueError:
            problems.append("%s: scores must be whole numbers" % where)
            continue

        game_id = "%s-%s-%s" % (row["date"].strip(), home["id"], away["id"])
        if game_id in seen:
            problems.append("%s: duplicate game %s" % (where, game_id))
            continue
        seen.add(game_id)

        games.append(
            {
                "id": game_id,
                "date": row["date"].strip(),
                "sport": rule["sport"],
                "season": rule["season"],
                "level": "varsity",
                "home": home["id"],
                "away": away["id"],
                "home_score": home_score,
                "away_score": away_score,
                "status": row["status"],
                # Derived, never typed: a district game is one between district members.
                "is_district": bool(home["district"]) and home["district"] == away["district"],
                "source": row["source"].strip(),
                "source_url": (row.get("source_url") or "").strip(),
            }
        )

    if problems:
        raise ValueError("\n".join(problems))
    return sorted(games, key=lambda g: (g["date"], g["id"]))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--alignment", nargs="+", default=["data/alignment/2024-25.json"])
    parser.add_argument("--rules", default="data/rules/2024-25/baseball/6B.json")
    parser.add_argument("--inbox", default="data/inbox")
    parser.add_argument("--out", default="data/games/2024-25/baseball.ndjson")
    args = parser.parse_args(argv)

    games = build_games(
        read_inbox(args.inbox),
        load_alignment(args.alignment),
        load_json(args.rules),
        ", ".join(args.alignment),
    )

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        for game in games:
            fh.write(json.dumps(game, ensure_ascii=False) + "\n")

    counted = [g for g in games if g["status"] in ("final", "forfeit")]
    print(
        "loaded %d games from %s (%d counted, %d not played)"
        % (len(games), args.inbox, len(counted), len(games) - len(counted))
    )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ValueError as exc:
        print("ingest failed:\n%s" % exc, file=sys.stderr)
        sys.exit(1)

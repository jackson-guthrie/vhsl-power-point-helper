"""Read Northern Virginia football results from novasportslive.com into inbox CSV.

Permission basis is in `ingest/sources.json`: that site's robots.txt is `Allow: /`
(only `/api/` and `/admin` are disallowed), which is an explicit invitation to read the
public pages. Requests go through `ingest.permissions.fetch`, so the User-Agent is honest,
the rate is one per second, and robots is re-checked on every call.

    python3 -m ingest.adapters.novasportslive --season 2026-27

Writes `data/inbox/football/<season>.csv` and `data/schools/<season>.json` (the
opponents discovered outside the region, with their class, so rider points can be priced).
"""

import argparse
import csv
import json
import os
import html as html_lib
import re

from ingest.permissions import fetch, load_sources

BASE = "https://www.novasportslive.com"
SLUGS = [
    "woodbridge", "gar-field", "forest-park", "colgan", "charles-colgan", "potomac",
    "c-d-hylton", "hylton", "freedom-woodbridge", "freedom",
    "battlefield", "gainesville", "patriot", "independence", "osbourn", "unity-reed",
    "osbourn-park",
    "colonial-forge", "brooke-point", "stafford", "mountain-view", "north-stafford",
    "hartwood",
]
HEADER = [
    "date", "sport", "season", "level", "home_school", "away_school",
    "home_score", "away_score", "status", "source", "source_url",
]


def _one(pattern, text, group=1):
    match = re.search(pattern, text)
    return match.group(group) if match else None


def parse_team(html):
    """(name, class, region, games, mascot) from one /teams/<slug> page."""
    body = html.replace("<!-- -->", "")
    name = _one(r'<h1[^>]*>\s*([^<]+?)\s*</h1>', body) or _one(r'aria-label="([^"]+)"', body)
    # The page ships entities: "Thomas Jefferson S&amp;T" slugified to `...-s-amp-t`, which
    # then matched nothing in the games. Unescape before anyone hashes the name.
    if name:
        name = html_lib.unescape(name).strip()
    klass = _one(r"Class (\d)", body)
    region = _one(r"Region (\d[A-D])", body)
    # The subtitle under the school name is the nickname, when the source has one.
    mascot = _one(r'<p class="mt-2 text-zinc-500">\s*([^<]+?)\s*</p>', body)

    games = []
    for block in body.split('<div data-game-id="')[1:]:
        status = _one(r'data-game-status="(\w+)"', block)
        label = _one(r'class="font-semibold">\s*([^<]+)', block)
        date = _one(r">(\d{4}-\d{2}-\d{2})<", block)
        score = re.search(r'tabular-nums">\s*(\d+)\s*-\s*(\d+)\s*<', block)
        if not (label and date):
            continue
        if score:
            team_score, opponent_score = int(score.group(1)), int(score.group(2))
        else:
            continue
        home = label.lower().startswith("vs")
        opponent = re.sub(r"^(at|vs)\s+", "", label).strip()
        games.append(
            {
                "date": date,
                "status": "final" if status == "final" else status or "final",
                "home": home,
                "opponent": opponent,
                "team_score": team_score,
                "opponent_score": opponent_score,
            }
        )
    return name, klass, region, games, mascot


def slugify(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--season", default="2026-27")
    parser.add_argument("--sport", default="football")
    parser.add_argument("--inbox", default="data/inbox/football")
    parser.add_argument("--alignment-out", default=None)
    parser.add_argument("--limit", type=int, default=80, help="max pages to fetch")
    args = parser.parse_args(argv)

    source = next(s for s in load_sources() if s["name"] == "novasportslive")
    alignment_out = args.alignment_out or "data/schools/%s.json" % args.season

    pages = {}          # slug -> parsed
    queue = list(SLUGS)
    rows = []
    seen_pages = 0
    known_ids = {}

    while queue and seen_pages < args.limit:
        slug = queue.pop(0)
        if slug in pages:
            continue
        url = "%s/teams/%s" % (BASE, slug)
        try:
            html = fetch(url, source)
        except Exception as error:                      # 404s are normal while probing slugs
            pages[slug] = None
            print("  skip %-22s %s" % (slug, error))
            continue
        seen_pages += 1
        name, klass, region, games, mascot = parse_team(html)
        if not name or not games:
            pages[slug] = None
            continue
        pages[slug] = {"name": name, "class": klass, "region": region, "games": games,
                       "mascot": mascot, "url": url}
        known_ids[slug] = name
        print("  %-22s %2d games  Class %s %s" % (slug, len(games), klass, region or ""))

        # Second level: pull opponents we have not seen, so rider points have real win counts.
        for game in games:
            other = slugify(game["opponent"])
            if other and other not in pages and other not in queue:
                queue.append(other)

    # Turn team-centric pages into neutral game rows, deduplicated by date + schools.
    games = {}
    for slug, page in pages.items():
        if not page:
            continue
        for game in page["games"]:
            home = slug if game["home"] else slugify(game["opponent"])
            away = slugify(game["opponent"]) if game["home"] else slug
            home_score = game["team_score"] if game["home"] else game["opponent_score"]
            away_score = game["opponent_score"] if game["home"] else game["team_score"]
            key = (game["date"], home, away)
            games[key] = {
                "date": game["date"],
                "sport": args.sport,
                "season": args.season,
                "level": "varsity",
                "home_school": home,
                "away_school": away,
                "home_score": home_score,
                "away_score": away_score,
                "status": game["status"],
                "source": "novasportslive",
                "source_url": page["url"],
            }

    if not games:
        # 503 or a paused deployment: every page came back empty. Writing an empty CSV would
        # wipe the cached results this build depends on, so keep what is on disk.
        print("source returned nothing (down or blocked); keeping the cached CSV")
        return 0

    raw_dir = os.path.join(args.inbox, "raw")
    os.makedirs(raw_dir, exist_ok=True)
    out = os.path.join(raw_dir, "novasportslive.csv")
    with open(out, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=HEADER)
        writer.writeheader()
        for key in sorted(games):
            writer.writerow(games[key])

    resolved = {slug for slug, page in pages.items() if page and page["class"]}
    stubs = {}
    for slug, page in pages.items():
        if not page:
            continue
        for game in page["games"]:
            other = slugify(game["opponent"])
            if other and other not in resolved:
                stubs[other] = game["opponent"]

    schools = []
    for slug, page in pages.items():
        if not page or not page["class"]:
            continue
        schools.append(
            {
                "id": slug,
                "name": page["name"],
                "class": int(page["class"]),
                "region": page["region"],
                "district": None,
                "mascot": page.get("mascot"),
                "aliases": [],
            }
        )
    for slug, name in stubs.items():
        schools.append(
            {"id": slug, "name": name, "class": None, "region": None, "district": None,
             "aliases": [], "note": "results not found on the source; rider points are a floor"}
        )
    # Merge into the identity registry rather than replacing it: other adapters write here
    # too, and a rebuild from one source must not drop what another one learned.
    payload = {"season": args.season, "sport": args.sport, "schools": []}
    if os.path.exists(alignment_out):
        with open(alignment_out, encoding="utf-8") as fh:
            payload = json.load(fh)
    by_id = {school["id"]: school for school in payload["schools"]}
    for school in schools:
        existing = by_id.get(school["id"])
        if existing is None:
            by_id[school["id"]] = school
        elif school.get("mascot"):
            existing["mascot"] = school["mascot"]
    payload["schools"] = sorted(by_id.values(), key=lambda school: school["id"])

    with open(alignment_out, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)
        fh.write("\n")

    print("wrote %d games to %s and %d schools to %s" % (len(games), out, len(schools), alignment_out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Resolve each Region 6B school to its ArbiterLive school and team ids, once.

This is a one-time resolver, not part of the pipeline: it runs when a season's ids need
rebuilding (roughly each August, and after realignment), writes a data file, and is then
not used again. `data/arbiter/<season>-teams.json` is the artifact anything downstream
reads.

    python3 tools/resolve_teams.py --season 2026-27

One request per second, honest User-Agent, no login. Ids come from the site's own pages:
`POST /School/Search` -> `/School/<id>` -> `/Teams?entityId=<id>`, which lists every team.
"""

import argparse
import html as H
import json
import os
import re
import time
import urllib.parse
import urllib.request

BASE = "https://www.arbiterlive.com"
UA = (
    "vhsl-power-point-helper/0.1 "
    "(one-time team id resolution; contact: %s)" % "https://www.linkedin.com/in/jacksonguthrie/"
)

# (school id, search term as a person would type it, allowed cities)
QUERIES = [
    ("woodbridge", "Woodbridge", ("Woodbridge",)),
    ("gar-field", "Gar-Field", ("Woodbridge",)),
    ("forest-park", "Forest Park", ("Woodbridge",)),
    ("charles-colgan", "Colgan", ("Manassas",)),
    ("potomac", "Potomac", ("Dumfries",)),
    ("c-d-hylton", "Hylton", ("Woodbridge",)),
    ("freedom-woodbridge", "Freedom", ("Woodbridge",)),
    ("battlefield", "Battlefield", ("Haymarket",)),
    ("gainesville", "Gainesville", ("Gainesville",)),
    ("patriot", "Patriot", ("Nokesville",)),
    ("independence", "Independence", ("Ashburn",)),
    ("osbourn", "Osbourn", ("Manassas",)),
    ("unity-reed", "Unity Reed", ("Manassas",)),
    ("osbourn-park", "Osbourn Park", ("Manassas",)),
    ("colonial-forge", "Colonial Forge", ("Stafford",)),
    ("brooke-point", "Brooke Point", ("Stafford",)),
    ("stafford", "Stafford", ("Fredericksburg", "Stafford")),
    ("mountain-view", "Mountain View", ("Stafford", "Fredericksburg")),
    ("north-stafford", "North Stafford", ("Stafford",)),
    ("hartwood", "Hartwood", ("Stafford", "Fredericksburg")),
]


def get(url, data=None):
    body = urllib.parse.urlencode(data).encode() if data else None
    request = urllib.request.Request(url, data=body, headers={"User-Agent": UA})
    with urllib.request.urlopen(request, timeout=25) as response:
        return response.read().decode("utf-8", "replace")


def search(term):
    """[(school_id, link_text), ...] from the school search."""
    html = get(BASE + "/School/Search", {"searchString": term})
    time.sleep(1.0)
    out = []
    for match in re.finditer(r'href="/School/(\d+)"[^>]*>(.*?)</a>', html, re.S):
        text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", match.group(2))).strip()
        out.append((match.group(1), text))
    return out


def school_page(entity_id):
    """(heading, address, {sport: {level: team_id}}) from a school page."""
    html = get(BASE + "/Teams?entityId=%s" % entity_id)
    time.sleep(1.0)
    heading = re.search(r"<h1[^>]*>\s*([^<]+?)\s*</h1>", html)
    # The address is split across <br> and &nbsp;, so flatten the page before matching.
    flat = re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", " ", html)))
    # Only look past the heading, so inline CSS numbers earlier in the page cannot match.
    tail = flat[flat.find(heading.group(1)):] if heading else flat
    address = re.search(r"([0-9][A-Za-z0-9 .#'-]{4,70}?),\s*VA\s*(\d{5})", tail)
    teams = {}
    for block in html.split('<div class="sportBox">')[1:]:
        sport = re.search(r"<h3>\s*([^<]+?)\s*<", block)
        if not sport:
            continue
        name = re.sub(r"\s+", " ", sport.group(1)).strip()
        for team_id, label in re.findall(
            r'data-teamid="(\d+)"[^>]*>\s*<a[^>]*>\s*([^<]+)', block
        ):
            teams.setdefault(name, {})[re.sub(r"\s+", " ", label).strip()] = team_id
    return (
        heading.group(1).strip() if heading else "",
        ("%s, VA %s" % (address.group(1).strip(), address.group(2))) if address else "",
        teams,
    )


def main(argv=None):
    from ingest.permissions import load_sources, require_permission

    require_permission(next(s for s in load_sources() if s["name"] == "arbiterlive"))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--season", default="2026-27")
    parser.add_argument("--out", default=None)
    parser.add_argument("--only", default="", help="comma separated school ids to re-resolve")
    args = parser.parse_args(argv)
    out_path = args.out or "data/arbiter/%s-teams.json" % args.season

    only = {s.strip() for s in args.only.split(",") if s.strip()}
    resolved, problems = [], []
    for school_id, term, cities in QUERIES:
        if only and school_id not in only:
            continue
        chosen = None
        for sid, text in search(term)[:6]:  # only plausible candidates cost a fetch
            if "high school" not in text.lower():
                continue
            heading, address, teams = school_page(sid)
            # The address is the disambiguator: "Potomac" is two different Virginia schools.
            if not re.search(r",\s*VA\s*\d{5}", address):
                continue
            if not any(city.lower() in address.lower() for city in cities):
                continue
            if term.lower().replace("-", " ") not in heading.lower().replace("-", " "):
                continue
            chosen = (sid, heading, address, teams)
            break
        if not chosen:
            problems.append("%s: no %r high school in %s" % (school_id, term, "/".join(cities)))
            print("  %-22s NO MATCH (%s)" % (school_id, "/".join(cities)))
            continue
        sid, heading, address, teams = chosen
        football = teams.get("Football", {})
        # Independence labels its varsity side "Boys Varsity - Varsity Football".
        varsity = next(
            (tid for label, tid in football.items() if label.lower().startswith("boys varsity")),
            None,
        )
        resolved.append(
            {
                "school": school_id,
                "arbiter_name": heading,
                "entity_id": sid,
                "address": address,
                "football_varsity_team_id": varsity,
                # Every sport and level the school page lists, so a new sport needs no
                # re-resolution - the ids are already here.
                "teams": teams,
                "sports": len(teams),
            }
        )
        print(
            "  %-22s %-40s entity=%-6s football=%-9s %s"
            % (school_id, heading[:40], sid, varsity or "-", address[-24:])
        )

    if only:
        try:
            with open(out_path, encoding="utf-8") as fh:
                previous = json.load(fh)["resolved"]
            order = [q[0] for q in QUERIES]
            kept = [e for e in previous if e["school"] not in only]
            resolved = sorted(kept + resolved, key=lambda e: order.index(e["school"]))
        except FileNotFoundError:
            pass

    payload = {
        "season": args.season,
        "sport": "football",
        "source": "arbiterlive.com school pages (one-time resolution)",
        "resolved": resolved,
        "problems": problems,
    }
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)
        fh.write("\n")

    print("\n%d resolved, %d unresolved -> %s" % (len(resolved), len(problems), out_path))
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
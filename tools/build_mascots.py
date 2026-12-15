"""Collect school mascots, with the season each one took effect.

Mascots change: a name that was fine in 2010 can be retired by a school board in 2023, and a
rating page that shows the current nickname against an old season is simply wrong. So a mascot
is stored as a dated entry rather than a field:

    "woodbridge": [{"mascot": "Vikings", "from": "2026-27", "to": null, ...}]

A change appends a new entry and closes the old one, so the history survives and a lookup can
say what a school was called in the season being displayed.

Source: the NOVA Sports Live school directory, which is `Allow: /` in robots.txt and is already
the source of the alignment. It carries mascot alongside class, region and district.
"""

import argparse
import json
import os
import re
import sys
import urllib.error

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ingest.adapters.novasportslive import BASE, slugify  # noqa: E402
from ingest.permissions import load_sources, fetch  # noqa: E402

DEFAULT_OUT = "data/schools/mascots.json"


def parse_directory(html):
    """Pull school_id/name/mascot triples out of the site's embedded school directory."""
    flat = html.replace('\\"', '"')
    found = {}
    for blob in flat.split('"school_id":"')[1:]:
        blob = blob.split('},{"')[0]
        name = re.search(r'"school_name":"([^"]*)"', blob)
        mascot = re.search(r'"mascot":"([^"]*)"', blob)
        if name and mascot and mascot.group(1):
            found[slugify(name.group(1))] = mascot.group(1).strip()
    return found


def merge(document, found, season, today):
    """Append only when the mascot actually changed; closing the previous entry."""
    schools = document.setdefault("schools", {})
    added, changed = 0, []
    for slug, mascot in sorted(found.items()):
        entries = schools.setdefault(slug, [])
        if not entries:
            entries.append(
                {"mascot": mascot, "from": season, "to": None,
                 "first_seen": today, "source": "novasportslive"}
            )
            added += 1
        elif entries[-1]["mascot"] != mascot and entries[-1]["from"] == season:
            # Same season, different source: a correction, not a rename. Overwrite in place so
            # the history keeps one entry per season instead of a zero-length transition.
            changed.append((slug, entries[-1]["mascot"], mascot))
            entries[-1]["mascot"] = mascot
        elif entries[-1]["mascot"] != mascot:
            entries[-1]["to"] = season
            entries.append(
                {"mascot": mascot, "from": season, "to": None,
                 "first_seen": today, "source": "novasportslive"}
            )
            changed.append((slug, entries[-2]["mascot"], mascot))
            added += 1
    return added, changed


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--season", default="2026-27")
    parser.add_argument("--sport", default="football")
    parser.add_argument("--out", default=DEFAULT_OUT)
    parser.add_argument("--today", default=None, help="ISO date; defaults to today")
    parser.add_argument(
        "--registry",
        default=None,
        help="schools file whose mascot field seeds members the directory does not list",
    )
    args = parser.parse_args(argv)

    today = args.today or __import__("datetime").date.today().isoformat()
    source = next(s for s in load_sources() if s["name"] == "novasportslive")
    # A source outage (503, a paused deployment, a robots change) is not a pipeline failure:
    # the ratings come from the cached inbox, and mascots can wait for the site to come back.
    try:
        html = fetch("%s/%s" % (BASE, args.sport), source)
    except (PermissionError, urllib.error.HTTPError, urllib.error.URLError, OSError) as error:
        print("source unavailable, keeping existing mascots: %s" % error)
        return 0
    found = parse_directory(html)
    # Team pages we already crawl for games also carry the nickname, and they cover schools the
    # directory omits. The directory wins where both have it.
    registry = args.registry or "data/schools/%s.json" % args.season
    if os.path.exists(registry):
        for school in json.load(open(registry, encoding="utf-8"))["schools"]:
            if school.get("mascot"):
                found[school["id"]] = school["mascot"]
    if not found:
        print("no mascots found in the directory; the page format may have changed")
        return 1

    document = {"as_of": today, "source": "%s/%s" % (BASE, args.sport), "schools": {}}
    if os.path.exists(args.out):
        with open(args.out, encoding="utf-8") as fh:
            document = json.load(fh)
    document["as_of"] = today

    # Collapse any zero-length transition an earlier run may have written.
    for slug, entries in list(document["schools"].items()):
        kept = [e for e in entries if e["to"] is None or e["to"] > e["from"]]
        if len(kept) != len(entries):
            print("  collapsed %s: %d entries had no span" % (slug, len(entries) - len(kept)))
            document["schools"][slug] = kept

    added, changed = merge(document, found, args.season, today)
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(document, fh, indent=2, sort_keys=True)
        fh.write("\n")

    print("read %d mascots, %d new entries, %d changed names"
          % (len(found), added, len(changed)))
    for slug, was, now in changed:
        print("  %-22s %s -> %s" % (slug, was, now))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

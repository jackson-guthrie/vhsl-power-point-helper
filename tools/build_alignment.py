"""Turn one region of `data/regions/<season>.json` into an alignment file.

The directory is the transcription step; this is the mechanical part, so a region stops being
hand-typed. It copies membership and district only — the class comes from the region code
(6C is Class 6) — and carries the source with it.

    python3 tools/build_alignment.py --season 2026-27 --region 6C
"""

import argparse
import html
import json
import os
import re


def slug(name):
    """Same rule the adapters use, so a generated id matches a scraped one."""
    return re.sub(r"[^a-z0-9]+", "-", html.unescape(name).lower()).strip("-")


def build(directory, season, region):
    schools = directory["regions"][region]
    return {
        "season": season,
        "sport": "football",
        "region": region,
        "class": int(region[0]),
        "source_url": directory["source_url"],
        "source_note": directory["source_note"],
        "verified": False,
        "schools": [
            {
                "id": slug(school["name"]),
                "name": html.unescape(school["name"]),
                "class": int(region[0]),
                "region": region,
                "district": school["district"],
                "aliases": [],
            }
            for school in schools
        ],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--season", default="2026-27")
    parser.add_argument("--region", required=True)
    parser.add_argument("--from", dest="source", default=None)
    parser.add_argument("--out", default=None)
    args = parser.parse_args(argv)

    source = args.source or "data/regions/%s.json" % args.season
    with open(source, encoding="utf-8") as fh:
        directory = json.load(fh)
    if args.region not in directory["regions"]:
        raise SystemExit("%s has no region %s" % (source, args.region))

    alignment = build(directory, args.season, args.region)
    out = args.out or "data/alignment/%s-%s.json" % (args.season, args.region)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(alignment, fh, indent=2)
        fh.write("\n")

    districts = sorted({school["district"] for school in alignment["schools"]})
    print(
        "wrote %d %s schools to %s (%s)"
        % (len(alignment["schools"]), args.region, out, ", ".join(districts))
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Stage every ratings file into site/data and write the index the page reads.

The site was written against a single slice; this is what makes the sport picker real.
Add a ratings file under `data/ratings/` and it appears in the UI with no code change.

    python3 tools/build_index.py --source data/ratings --dest site/data
"""

import argparse
import glob
import json
import os
import shutil


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default="data/ratings")
    parser.add_argument("--dest", default="site/data")
    args = parser.parse_args(argv)

    os.makedirs(args.dest, exist_ok=True)
    entries = []

    # A slice with nothing to show is not offered: a region with no public results is left out
    # of the pickers entirely rather than listed and empty.
    for path in sorted(glob.glob(os.path.join(args.source, "**", "*.json"), recursive=True)):
        with open(path, encoding="utf-8") as fh:
            ratings = json.load(fh)
        if not ratings.get("rated_teams"):
            continue
        name = "%s-%s-%s.json" % (ratings["season"], ratings["sport"], ratings["region"])
        shutil.copyfile(path, os.path.join(args.dest, name))
        entries.append(
            {
                "season": ratings["season"],
                "sport": ratings["sport"],
                "region": ratings["region"],
                "file": "data/" + name,
                "rated_teams": ratings["rated_teams"],
                "member_teams": ratings["member_teams"],
                "games": ratings["games_counted"],
                "as_of": ratings["as_of"],
                "verified": bool(ratings["rule"].get("verified")),
            }
        )

    # Drop slice files left over from a run that offered them, so a local serve matches.
    kept = {e["file"].split("/", 1)[1] for e in entries}
    for stale in glob.glob(os.path.join(args.dest, "*.json")):
        if os.path.basename(stale) not in kept and os.path.basename(stale) != "index.json":
            os.remove(stale)

    entries.sort(key=lambda e: (e["season"], e["sport"]), reverse=True)
    with open(os.path.join(args.dest, "index.json"), "w", encoding="utf-8") as fh:
        json.dump({"slices": entries}, fh, indent=2)
        fh.write("\n")

    print("staged %d slice%s: %s" % (len(entries), "" if len(entries) == 1 else "s",
          ", ".join("%s %s" % (e["sport"], e["season"]) for e in entries)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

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

    # A rule file with no ratings yet is still a slice the UI should offer, so the picker
    # can say "no results" instead of pretending the sport does not exist.
    built = set()
    for path in sorted(glob.glob(os.path.join(args.source, "**", "*.json"), recursive=True)):
        with open(path, encoding="utf-8") as fh:
            ratings = json.load(fh)
        name = "%s-%s-%s.json" % (ratings["season"], ratings["sport"], ratings["region"])
        shutil.copyfile(path, os.path.join(args.dest, name))
        built.add((ratings["season"], ratings["sport"], ratings["region"]))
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

    for rule_path in sorted(glob.glob("data/rules/*/*/*.json")):
        with open(rule_path, encoding="utf-8") as fh:
            rule = json.load(fh)
        key = (rule["season"], rule["sport"], rule["region"])
        if key in built:
            continue
        entries.append(
            {
                "season": rule["season"],
                "sport": rule["sport"],
                "region": rule["region"],
                "file": None,
                "rated_teams": 0,
                "member_teams": 0,
                "games": 0,
                "as_of": None,
                "verified": bool(rule.get("verified")),
            }
        )

    entries.sort(key=lambda e: (e["season"], e["sport"]), reverse=True)
    with open(os.path.join(args.dest, "index.json"), "w", encoding="utf-8") as fh:
        json.dump({"slices": entries}, fh, indent=2)
        fh.write("\n")

    print("staged %d slice%s: %s" % (len(entries), "" if len(entries) == 1 else "s",
          ", ".join("%s %s" % (e["sport"], e["season"]) for e in entries)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

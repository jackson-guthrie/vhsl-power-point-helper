"""Merge per-source CSVs into the canonical games file.

The pipeline must not depend on one source, because no single permitted source covers
every sport. So every source writes `data/inbox/<sport>/raw/<name>.csv`, this step picks
a winner for each game by an explicit precedence order, and disagreements are written to
`data/conflicts.json` instead of being silently resolved.

    python3 -m ingest.reconcile --inbox data/inbox/football \
        --precedence ad-export novasportslive

Writes `<inbox>/games.csv` (what `ingest.load` reads) and `data/conflicts.json`.
"""

import argparse
import csv
import glob
import json
import os

KEY = ("date", "home_school", "away_school")
FIELDS = [
    "date", "sport", "season", "level", "home_school", "away_school",
    "home_score", "away_score", "status", "source", "source_url",
]


def read_rows(paths):
    rows = []
    for path in sorted(paths):
        with open(path, newline="", encoding="utf-8-sig") as fh:
            for row in csv.DictReader(fh):
                if any((value or "").strip() for value in row.values()):
                    rows.append(row)
    return rows


def game_key(row):
    return tuple((row.get(field) or "").strip() for field in KEY)


def scores(row):
    return (int(row["home_score"]), int(row["away_score"]))


def merge(rows, precedence):
    """One row per game, plus a list of disagreements between sources."""
    rank = {name: index for index, name in enumerate(precedence)}
    winners = {}
    conflicts = []

    for row in rows:
        key = game_key(row)
        current = winners.get(key)
        if current is None:
            winners[key] = row
            continue
        if scores(row) != scores(current):
            conflicts.append(
                {
                    "game": dict(zip(KEY, key)),
                    "sources": [
                        {"source": current.get("source"), "score": "%d-%d" % scores(current)},
                        {"source": row.get("source"), "score": "%d-%d" % scores(row)},
                    ],
                    "kept": min(
                        [current, row], key=lambda r: rank.get(r.get("source"), len(rank))
                    ).get("source"),
                }
            )
        if rank.get(row.get("source"), len(rank)) < rank.get(current.get("source"), len(rank)):
            winners[key] = row

    return [winners[key] for key in sorted(winners)], conflicts


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inbox", default="data/inbox/football")
    parser.add_argument(
        "--precedence",
        nargs="+",
        default=["ad-export", "novasportslive"],
        help="source names, most trusted first",
    )
    parser.add_argument("--conflicts", default="data/conflicts.json")
    args = parser.parse_args(argv)

    raw = sorted(glob.glob(os.path.join(args.inbox, "raw", "*.csv")))
    if not raw:
        print("no raw sources in %s/raw - nothing to merge" % args.inbox)
        return 1

    rows, conflicts = merge(read_rows(raw), args.precedence)

    out = os.path.join(args.inbox, "games.csv")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)

    with open(args.conflicts, "w", encoding="utf-8") as fh:
        json.dump({"sources": [os.path.basename(p) for p in raw], "conflicts": conflicts}, fh, indent=2)
        fh.write("\n")

    print(
        "merged %d games from %d sources (%d row%s) - %d disagreement%s"
        % (len(rows), len(raw), sum(1 for _ in rows), "", len(conflicts), "" if len(conflicts) == 1 else "s")
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

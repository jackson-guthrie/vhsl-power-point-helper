# vhsl-power-point-helper

Repository for calculating regional rankings, power points, etc. in the context of VHSL
Athletics.

**Current prototype: baseball, Class 6 Region B, 2025 season.** It computes every team's
power-point rating from game results, ranks the region, and shows the exact arithmetic
behind each number — one row per game, so a coach can check it by hand.

Runs on Python's standard library alone. No dependencies, no server, no database.

## Quickstart

```bash
make test          # 20 unit tests, no network
make ingest rate   # read data/inbox/*.csv, write data/ratings/…
make serve         # http://localhost:8000
```

`make all` does ingest → rate → site in one go, which is also what the nightly workflow
runs.

## How it fits together

```
data/inbox/*.csv            <- people type or paste results here (the only input)
        │  ingest/load.py       validate, resolve school names, derive district flag
        ▼
data/games/…ndjson          <- canonical games, one JSON object per line
        │  rating/engine.py     pure function: games + alignment + rule -> ratings
        ▼
data/ratings/…6B.json       <- teams, ranks, and a per-game breakdown
        │  make site
        ▼
site/                       <- one HTML page, one JS file, one CSS file
```

- `data/alignment/2024-25.json` — who is in Region 6B, their class and district.
- `data/rules/2024-25/baseball/6B.json` — the point table, plus a `verified` flag and the
  assumptions the rule rests on. Every rule carries its source; `verified: false` makes
  the site show a warning banner.
- `rating/engine.py` has no I/O, no network and no clock, so the same inputs always
  produce the same file. Ranking rounds half-up to two decimals via `Decimal`.

## Adding a sport or region

Add a rule file and an alignment file; the engine and the site do not change. Football is
the known exception: it needs rider points, which depend on opponents' records, so it
needs a new rule family in the engine — see `the project notes`.

## The nightly workflow

`.github/workflows/nightly.yml` runs tests on every push, and on the nightly schedule or a
manual dispatch it ingests, rates, commits the refreshed data and uploads the site
artifact. A failure opens (or comments on) a single `pipeline-alert` issue; GitHub emails
you by default. A bad data refresh cannot take the site down, because the deploy job only
runs after a successful build, so the last good deploy stays live. An out-of-season night
with no games exits 0.

Deploy is switched off until the repo is public and Pages is enabled — set the repository
variable `DEPLOY_ENABLED=true` when it is.

## What this project will not do

It does not scrape ArbiterSports, ArbiterLive, MaxPreps or any other vendor site, and it
does not use anybody's account to fetch data. Those sites' robots.txt and terms forbid it,
and Virginia's computer-crimes statute makes "without authority" copying a criminal
matter, not just a contractual one. Data comes from a lawful handoff — an AD's export, a
scorebook, a published schedule — as CSV. See "Hard compliance rules" in `the build brief`.

Results are recomputed from those games; nothing is copied from a vendor's page. The site
is unofficial and not affiliated with or endorsed by VHSL, ArbiterSports or any school.

## License

MIT — see `LICENSE`.

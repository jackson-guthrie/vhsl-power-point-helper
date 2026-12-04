# vhsl-power-point-helper

Repository for calculating regional rankings, power points, etc. in the context of VHSL
Athletics.

**Current prototype: baseball, Class 6 Region B, 2025 season.** It computes every team's
power-point rating from game results, ranks the region, and shows the exact arithmetic
behind each number — one row per game, so a coach can check it by hand.

Runs on Python's standard library alone. No dependencies, no server, no database.

## Running it

```bash
make all      # merge sources -> ingest -> rate -> stage site/data + index.json
make serve    # builds, then serves site/ at http://localhost:8000
make test     # 45 tests, no network
make check    # re-rate 2026-10-23 and compare to the region's own sheet
make teams    # re-resolve school -> Arbiter ids (once a season)
```

`make serve` runs the build first, so a fresh clone works with that one command. To look at
it from another device on the same network:
`python3 -m http.server 8000 --bind 0.0.0.0 --directory site`.

### No Docker

The site is four static files and the pipeline is Python standard library only. A container
would add an image, a port map and a data volume in order to run
`python3 -m http.server`, and the nightly refresh already runs on GitHub Actions. It earns
its keep only if this ever needs to run unattended on a machine you own — and even then a
systemd timer calling `make all && make publish` is smaller than a Dockerfile.

## Quickstart

```bash
make test          # 20 unit tests, no network
make ingest rate   # read data/inbox/*.csv, write data/ratings/…
make serve         # http://localhost:8000
```

`make all` does ingest → rate → site in one go, which is also what the nightly workflow
runs. `make publish` pushes the numbers to the `data` branch; `make publish-dry` shows
what would go up without touching the remote. `make demo` builds a complete, clearly
labelled example from six fictional schools, so the whole pipeline can be seen working
without any real school's data.

## How it fits together

```
data/inbox/*.csv            <- people type or paste results here (the only input)
        │  ingest/load.py       validate, resolve school names, derive district flag
        ▼
data/games/…ndjson          <- canonical games, one JSON object per line
        │  rating/engine.py     pure function: games + alignment + rule -> ratings
        ▼
data/ratings/…6B.json       <- teams, ranks, and a per-game breakdown (gitignored)
        │  make site / publish.py
        ▼
site/ + the `data` branch   <- one static page; the numbers live on their own branch
```

### Where the data lives

The code tree holds source only. `make all` stages every slice into `site/data/` plus
`index.json`; `publish.py` mirrors that directory onto an orphan `data` branch. The page
reads the staged copy, which is what ships with the deploy, and the branch is the archive
other tools can read. Nightly refreshes never touch `main`, and a run that fails halfway
cannot leave the repository half-written.

- Local: `make serve` reads `site/data/`, so it works offline.
- CI: the `nightly` workflow runs `make all`, then `publish.py`; the deploy job ships
  `site/`, which already carries the same JSON.
- `publish.py` refuses to push when every slice has zero rated teams, so a broken source
  cannot blank the live site.
- Publishing over `raw.githubusercontent.com` needs a **public** repo. Until then the branch
  exists (and is readable with a token) but 404s to the browser. Swap in an R2/S3 URL if you
  would rather keep the repo private.

- `data/alignment/<season>.json` — who is in Region 6B, their class and district. This is the
  only file that grants membership; VHSL defines it, by season, and nothing generated writes
  to it.
- `data/schools/<season>.json` — every school we have a game for, including opponents from
  other regions and states. Region and district are dropped when this is loaded, so a scraped
  school can never become a member of Region 6B; its class is kept, because non-district
  points are priced by the opponent's class.
- `data/rules/<season>/<sport>/6B.json` — the point table, plus a `verified` flag and the
  assumptions the rule rests on. Every rule carries its source. The page shows numbers only;
  the rule's verification state lives here and in `the project notes`, not as a disclaimer on screen.

### Views and the sport picker

Two hash-routed views, no framework, and two menus in the masthead — sport and season — that
pick the slice to show:

- `#/<season>/<sport>/<region>` — standings, filterable by district.
- `#/<season>/<sport>/<region>/team/<id>` — one team's season: rating, rank, record and
  every game with base points, rider points, opponent record and running total, so the
  arithmetic is checkable line by line. Opponent names link to their own pages.

`tools/build_index.py` scans `data/ratings/` and writes `site/data/index.json`; the page
reads that index, so **adding a sport is a data change, not a code change**: drop
`data/rules/<season>/<sport>/<region>.json` and an alignment file, run `make rate` with the
`SPORT=` and `SEASON=` overrides, and it appears in the menu. A rule file with no ratings
yet still appears, labelled `no results`, so the picker never pretends a sport does not
exist.

Each view is a real URL, so a coach can be sent a link straight to their team.


The masthead carries a generated badge (`site/logo.png`) rather than a school or
association mark, since the project is independent.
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

### Making it actually update daily

The workflow runs every night, but a nightly run can only publish what is in
`data/inbox/`. So the cadence is set by the input, not by cron. Three ways, in order of
effort:

1. **Sixty seconds a day.** Paste the day's results into `data/inbox/baseball-2024-25.csv`
   (or drop a new dated CSV beside it), then `make all && make publish`. Two or three rows
   is a normal day.
2. **A second public source.** Anything you can read goes in `data/inbox/<sport>/raw/`
   as a CSV; the merge step reconciles it against the others and records disagreements.
3. **A written grant** (`ingest/README.md`). Then one adapter makes it unattended — and an
   adapter is small: it calls `ingest.permissions.fetch` and writes CSV rows to the inbox.
   Nothing in `rating/` or `site/` changes.

The page is built to make the difference visible: it prints how long ago the last result
was entered, and turns that line bold once the data is more than two days old. A green
workflow with week-old data reads as stale, not as fresh — that is the failure mode worth
guarding against.

## What this project will not do

It does not scrape ArbiterSports, ArbiterLive, MaxPreps or any other vendor site, and it
does not use anybody's account to fetch data. Those sites' robots.txt and terms forbid it,
and Virginia's computer-crimes statute makes "without authority" copying a criminal
matter, not just a contractual one. Data comes from public sources that permit reading,
reconciled against each other, with a CSV file as the manual fallback. See "Hard compliance
rules" in `the build brief`.

`ingest/permissions.py` enforces that rather than trusting good intentions: the only
network call in the repo refuses to run unless the source has a written grant recorded in
`ingest/sources.json` *and* passes its own `robots.txt` at request time. The registry ships
empty, so today nothing can be fetched at all. `python3 -m ingest.permissions` shows what
is registered; `ingest/README.md` lists the three lawful routes and what each one needs.

Results are recomputed from those games; nothing is copied from a vendor's page. The site
is unofficial and not affiliated with or endorsed by VHSL, ArbiterSports or any school.

## License

MIT — see `LICENSE`. That is deliberate.

A hobby project that is trying not to look like a product should not ship a licence that
looks like a product's. MIT asks nothing of anyone and grants nothing to the author, which
is the honest description of what this is. A non-commercial licence (PolyForm, CC BY-NC)
would not reduce exposure to a data source's terms — those govern *access*, not downstream
licensing — and it would stop the project being open source while signalling that
competition was on someone's mind. If the code is ever republished commercially by a third
party, the remedy is a name/trademark issue, not a licence one.


<p align="center">
  <a href="https://powerpointsva.com">
    <img src="assets/logo.png" alt="VHSL Power Point Rankings" width="180">
  </a>
</p>

<h2 align="center"><a href="https://powerpointsva.com">powerpointsva.com</a></h2>

<p align="center">
  Virginia high-school football power points (Class 6, Regions 4C / 5D / 6B / 6C / 6D) and
  Region 6B boys and girls basketball, computed from game results. Every number is shown with
  the arithmetic behind it, one row per game, so a coach or athletic director can check it by
  hand.
</p>

<p align="center">
  <a href="https://github.com/jackson-guthrie/vhsl-power-point-helper/actions/workflows/nightly.yml"><img src="https://github.com/jackson-guthrie/vhsl-power-point-helper/actions/workflows/nightly.yml/badge.svg" alt="nightly"></a>
</p>

- Python standard library only. No dependencies, no build step, no server.
- Static site (four files) on Cloudflare Pages; data in Supabase; refreshed nightly by GitHub
  Actions.
- Unofficial, independent project. Not affiliated with or endorsed by VHSL, ArbiterSports,
  the VDOE, or any school.

## What it does

| | |
| --- | --- |
| **Standings** | `#/<season>/<sport>/<region>` — rank, district, W–L, games played, points, rating, cut line |
| **Team page** | `#/<season>/<sport>/<region>/team/<id>` — record, rating, and every counted game: opponent, opponent record, base, rider, running total |
| **Pickers** | Sport, season, and region menus driven by the data; a region with no results is not listed |
| **Dated mascots** | `Woodbridge Vikings` in 2026-27, with the season a nickname took effect |

## Quick start

```bash
git clone https://github.com/jackson-guthrie/vhsl-power-point-helper.git
cd vhsl-power-point-helper
make test       # 61 unit tests, no network
make all        # merge sources -> load -> rate every sport -> stage site/data
make serve      # http://localhost:8000
```

`make serve` runs the build first, so a fresh clone works with one command. To view it from
another device on the same network: `python3 -m http.server 8000 --bind 0.0.0.0 --directory site`.

Other targets:

| target | does |
| --- | --- |
| `make crawl` | fetch the live sources (ArbiterLive team pages, NOVA Sports Live); an unreachable source is skipped and its cached CSV kept |
| `make rate SPORT=boys-basketball REGION=6B SEASON=2026-27` | rate one slice only |
| `make check` | re-rate 2026-10-23 and compare with the region's own points sheet (20/20) |
| `make check-live` | hash the deployed assets and walk every slice on powerpointsva.com |
| `make check-cloud` | inspect what is published in Supabase |
| `make teams` | re-resolve school → Arbiter team ids (once a season) |
| `make publish` / `make publish-dry` | write the ratings to Supabase / print the rows |

## How it fits together

```
data/inbox/<sport>/raw/*.csv     adapters write what they read (arbiterlive, novasportslive)
data/inbox/<sport>/games.csv     optional hand-entered results
        │  ingest/reconcile.py      one row per game; disagreements go to data/conflicts.json
        │  ingest/load.py           validate, resolve school names, derive district flag
        ▼
data/games/<season>/<sport>.ndjson   canonical games, one JSON object per line
        │  rating/engine.py         pure function: games + alignment + rule -> ratings
        ▼
data/ratings/<season>/<sport>/<region>.json   teams, ranks, per-game breakdown
        │  tools/build_index.py     staged into site/data (local preview)
        │  publish_supabase.py      rows into Postgres (nightly)
        ▼
site/  +  Supabase  →  powerpointsva.com
```

The page reads two read-only Supabase views, `slice_index` and `slice_documents`, at runtime,
so a data refresh never touches `main` and never needs a redeploy. With `site/config.js`
empty the page falls back to the built `site/data/` for offline local preview.

## Data model

- **Membership is VHSL's.** `data/alignment/<season>*.json` is the only file that grants a
  school a region and district; nothing generated writes to it.
- **Identity is everyone else.** `data/schools/<season>.json` holds every school seen in a
  game, including out-of-region and out-of-state opponents. Region and district are dropped
  on load, so a scraped school can never become a region member; its class is kept, because
  non-district points are priced by the opponent's class.
- **Rules are data.** `data/rules/<season>/<sport>/<region>.json` carries the point table,
  assumptions, and a `verified` flag. Four families exist:
  `flat_rider` (26 win / 14 loss + 2 per opponent win when you beat them, 1 when you lose —
  Region 6B football), `class_points` (same, with the rate set by the higher class, for
  Class 1–5 regions), `class_flat`, and `rpi` (weights on own / opponents' / opponents'
  opponents' win rate).
- **Verified flags tell the truth.** Football 6B's rule reconciles 20/20 against the
  region's 10/23 sheet. RPI for 6C and the class-points rules for 3B/4B/4C/5D are
  corroborated against published standings but marked `verified: false`. Basketball uses
  football's arithmetic at Region 6B's direction, also `verified: false`.
- **Mascots are dated.** `data/schools/mascots.json` stores a list of
  `{mascot, from, to}` ranges; a rename appends and closes the old entry, so a 2026 page
  never shows a nickname retired earlier.
- **Exact math.** `rating/engine.py` uses `Decimal` with `ROUND_HALF_UP`; ratings are 2 dp
  (4 dp for RPI). The engine has no I/O, no network and no clock — same inputs, same file.

## Adding a sport or region

1. Add `data/alignment/<season>-<REGION>.json` (members, class, district).
2. Add `data/rules/<season>/<sport>/<REGION>.json` (pick a family, set
   `counted_games_limit`, `season_start`, `verified`, and where the rule came from).
3. If the source needs an adapter, write `ingest/adapters/<name>.py` that emits CSV rows into
   `data/inbox/<sport>/raw/`; `reconcile` picks one row per game across sources.
4. `make all` — the sport and region appear in the menus. No site code changes.

A region does not ship until most of its teams have a near-full season: `rating/build.py`
withholds a slice whose median team has fewer than `min_median_games` (or
`counted_games_limit - 2`) games, and `publish_supabase.py` skips slices with zero rated
teams.

## Repository layout

```
ingest/      adapters, reconcile, load, permission module
rating/      engine.py (pure), build.py (CLI + integrity check)
site/        index.html, app.js, style.css, config.js, _headers, logo.png
tools/       build_index, build_mascots, resolve_teams, check_snapshot, check_live, check_supabase
supabase/    schema.sql (tables, RLS, two views) + README
data/        alignment, schools, rules, inbox, arbiter ids
tests/       unittest suite (no network)
.github/     nightly.yml (test, crawl, build, publish), schema.yml
```

## Data sources

- **ArbiterLive** team pages — varsity schedules and scores for Region 6B (football, boys and
  girls basketball). Public pages, one request per second, honest User-Agent, no account.
- **NOVA Sports Live** — Northern Virginia results and school directory (mascots); football
  regions 4C/5D/6C/6D.
- **CSV inbox** — any spreadsheet of results in `data/inbox/<sport>/games.csv`.

An adapter is small: fetch pages at one request per second, write rows to
`data/inbox/<sport>/raw/<name>.csv`, and let `reconcile` merge them. Disagreements between
sources are recorded in `data/conflicts.json`, never silently resolved.

## Nightly workflow

`.github/workflows/nightly.yml` runs the tests on every push. On schedule (06:17 UTC) or
manual dispatch it crawls, rebuilds, and publishes to Supabase. A failure opens or comments
on one `pipeline-alert` issue; the next green run closes it. A run that dies before the
publish step leaves the previous night's data untouched.

## Contributing

Issues and pull requests are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md). Security
reports: [SECURITY.md](SECURITY.md).

## License

[PolyForm Noncommercial 1.0.0](LICENSE). Free to use, change and share for
noncommercial purposes — personal, educational, research, charitable. Commercial use is not
permitted. This is a source-available licence, not an OSI-approved open-source one, because
open-source licences by definition allow commercial use.

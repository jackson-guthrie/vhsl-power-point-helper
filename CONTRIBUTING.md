# Contributing

Thanks for taking a look. This project is small on purpose: Python's standard library, a
static page, and a nightly job. Issues and pull requests are welcome.

## Getting set up

Python 3.10+ (3.12 in CI). Nothing to install.

```bash
git clone https://github.com/jackson-guthrie/vhsl-power-point-helper.git
cd vhsl-power-point-helper
make test        # unittest suite, no network
make all         # rebuild every slice into data/ratings and site/data
make serve       # http://localhost:8000
```

`make check` reproduces the 2026-10-23 Region 6B sheet (20/20) — if you touch the engine or a
data path, that has to stay 20/20. `make demo` builds a fictional example so you can see the
whole pipeline without real schools.

## Where things live

| path | what belongs there |
| --- | --- |
| `ingest/adapters/` | one module per data source; writes CSV rows into `data/inbox/<sport>/raw/` |
| `ingest/reconcile.py` | picks one row per game across sources; records disagreements |
| `ingest/load.py` | validates rows, resolves school names, derives district flags |
| `rating/engine.py` | pure rating function — no I/O, no network, no clock |
| `rating/build.py` | CLI wrapper and the integrity check for one slice |
| `site/` | the whole front end: one HTML file, one JS file, one CSS file |
| `tools/` | build index, mascots, team resolution, snapshot and live checks |
| `data/` | alignment (membership), schools (identity), rules, inbox, arbiter ids |

## Adding a region or a sport

Both are data changes until they are not:

1. **Alignment** — `data/alignment/<season>-<REGION>.json` lists the member schools with
   class and district. VHSL defines this; copy it from the published alignment.
2. **Rule** — `data/rules/<season>/<sport>/<REGION>.json`. Pick a family (`flat_rider`,
   `class_points`, `class_flat`, `rpi`), fill in the numbers, and say where the rule came
   from. Mark `verified: true` only if it reproduces the region's own published standings.
3. **Ids** — `data/arbiter/<season>-teams.json` holds each school's Arbiter team ids. Add a
   query to `tools/resolve_teams.py` (school name, search term, expected city) and run
   `make teams`.
4. **Build** — `make all`. The sport shows up in the menu. If the median team has fewer than
   `min_median_games` (default `counted_games_limit - 2`) games, the slice ships without a
   table and is not listed — that is deliberate.

A new sport or region does **not** need site code. A new *rule family* does: add a branch in
`rating/engine.py` and a matching check in `rating/build.py`.

## Adding a data source

Write `ingest/adapters/<name>.py` that reads public pages at no more than one request per
second with an honest User-Agent and writes rows to `data/inbox/<sport>/raw/<name>.csv`.
`ingest/reconcile.py` merges sources by `(date, home_school, away_school)` and writes
disagreements to `data/conflicts.json`. Never invent, infer, or fill in a missing result.

## House rules

- **Exact numbers.** Use `Decimal` with `ROUND_HALF_UP`, not floats, for ratings and points.
- **Determinism.** The engine is a pure function. A rating must be reproducible from the
  committed files with no network and no clock.
- **Never promote an opponent.** Membership comes only from `data/alignment/`. The registry
  in `data/schools/` is identity; loading strips region and district so a scraped school
  cannot join a region.
- **Say when a rule is unverified.** Set `verified: false` and record where it came from and
  what it assumes. Don't present a guess as a VHSL rule.
- **No secrets in the repo.** `tests/test_secrets.py` fails on keys, tokens, private keys and
  email addresses. The browser needs only the Supabase publishable key in `site/config.js`;
  the service key exists only as a GitHub Actions secret.
- **Tests first.** Every change to the engine, ingest or publishing comes with a test that
  fails before it. The whole suite runs offline.
- **Keep the diff small.** Stdlib only. A new dependency needs a reason in the PR.

## Pull requests

- One theme per PR, with a line on what you verified and how (command and output).
- CI runs `make test` on every push. A green nightly run proves the crawl, build and publish
  paths still work end to end.
- Commit messages: short imperative subject and a body that says why, not just what.
- By contributing you agree your work is licensed under the project's PolyForm Noncommercial
  1.0.0 licence (noncommercial use only).

Be civil. Disagreement about a rating rule is fine; it is usually settled by finding the
region's published sheet.

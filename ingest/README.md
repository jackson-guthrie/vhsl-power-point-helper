# Ingest

Everything between a source of game results and `data/games/`.

## `load.py`

Reads `<inbox>/games.csv` and writes canonical games to `data/games/<season>/<sport>.ndjson`.
It validates rows, resolves school names against the alignment and school registry, and
derives the district flag. Unknown school names are an error, not a guess.

```bash
python3 -m ingest.load --alignment data/alignment/2026-27*.json data/schools/2026-27.json \
    --rules data/rules/2026-27/football/6B.json \
    --inbox data/inbox/football --out data/games/2026-27/football.ndjson
```

## `reconcile.py`

Each adapter writes `data/inbox/<sport>/raw/<source>.csv`. `reconcile` picks one row per game
by an explicit precedence order and records disagreements in `data/conflicts.json` instead of
resolving them silently:

```bash
python3 -m ingest.reconcile --inbox data/inbox/football --precedence arbiterlive novasportslive
```

The merged result is `<inbox>/games.csv`, which is all `load.py` reads. Adding a source is a
CSV drop plus a name in the precedence list, not a code change.

## `adapters/`

| adapter | what it reads | writes |
| --- | --- | --- |
| `arbiterlive.py` | ArbiterLive varsity team pages (`--sport football\|boys-basketball\|girls-basketball`) | `data/inbox/<sport>/raw/arbiterlive.csv` |
| `novasportslive.py` | NOVA Sports Live football pages and school directory | `data/inbox/football/raw/novasportslive.csv`, `data/schools/<season>.json` |

Both fetch at one request per second with an identifying User-Agent, never log in, and skip
rows without a score (unplayed, canceled, TBA) or with a `T 0-0` placeholder. If a source
returns nothing at all, the adapter leaves the cached CSV alone and exits 0.

## `permissions.py`

A small gate for sources that want to go through it: a source is registered in
`sources.json` with `granted_by` and `reference`, and `fetch()` checks robots.txt, adds the
User-Agent, a 20s timeout, and a 1 req/sec floor per host. `python3 -m ingest.permissions`
prints what is registered.

## Adding an adapter

Write `adapters/<name>.py` that reads public pages and emits rows into
`data/inbox/<sport>/raw/<name>.csv` with the columns in `ingest.load.HEADER`. Then add the
name to the precedence list in `Makefile`'s `merge` target and to `make crawl`.

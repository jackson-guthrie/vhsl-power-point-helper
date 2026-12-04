# Inbox — where results come from

One row per completed or scheduled varsity game. Every `*.csv` in this folder is read.

```
date,sport,season,level,home_school,away_school,home_score,away_score,status,source,source_url
2025-04-08,baseball,2024-25,varsity,Battlefield,Patriot,4,2,final,scorebook,
2025-04-10,baseball,2024-25,varsity,Gar-Field,Woodbridge,1,1,postponed,scorebook,
```

| column | notes |
| --- | --- |
| `date` | `YYYY-MM-DD`. Keep it as text; it is only used for ordering and the "as of" date. |
| `sport` / `season` / `level` | Must match the rule file, or ingest fails. `level` is `varsity` only. |
| `home_school` / `away_school` | Any name or alias from `data/alignment/2024-25.json`. Case does not matter. |
| `home_score` / `away_score` | Whole numbers. For a forfeit, use the official forfeit score (7–0 by convention). |
| `status` | `final`, `forfeit`, `canceled`, `postponed`. Only final and forfeit count. |
| `source` | Where the row came from: `scorebook`, `ad-export`, `district-report`, … Shown on the site. |
| `source_url` | Optional link to the published result. |

**Only five columns are required:** `date`, `home_school`, `away_school`, `home_score`,
`away_score`. The rest default to `final` / `import` / `varsity` / the rule's sport and
season. So a spreadsheet you already keep usually works untouched — headers are matched
ignoring case and
punctuation, and common export names are recognized:

| export header | maps to |
| --- | --- |
| `Game Date`, `Date Played` | `date` |
| `Home Team`, `Host` | `home_school` |
| `Visitor`, `Visiting Team`, `Away Team` | `away_school` |
| `Home Score`, `Visitor Score`, `Home Runs` | `home_score` / `away_score` |
| `Status`, `Game Status` | `status` |
| `Notes`, `Attendance`, anything else | ignored |

If a column is genuinely missing, ingest names it — `missing away_score` is a prompt to add
the column, not a crash.

Then:

```
make ingest rate site
```

Schools from **outside** Region 6B also belong in the alignment file, with `"region": null`
and their real class — the engine needs an opponent's class to score a non-district game,
and it refuses to guess. (Riverbend and Massaponax, for example, are Class 5 schools that
Commonwealth District teams play.)

Ingest reports **every** problem at once with file and line number, so fix the list and
run it again. Unknown schools are an error by design — add them to
`data/alignment/2024-25.json` rather than misspelling them.

## How to fill this in without scraping

Type it from a published score, a bracket, or a scorebook you keep yourself. This file is
the manual door: it exists for the seasons and sports no public source covers, and for
spot corrections when a source is wrong.

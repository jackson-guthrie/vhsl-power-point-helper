# Hosting: Supabase for the data, Cloudflare Pages for the app

The site is four static files. The data lives in Postgres and is read over HTTPS through two
views, so a nightly build never has to redeploy the front end and the games stay queryable.

```
GitHub Actions (nightly)          Browser
  make all                          GET /rest/v1/slice_index      -> the two menus
  python3 publish_supabase.py  ->   GET /rest/v1/slice_documents -> one standings document
        |                                   ^
        v                                   |
   Supabase Postgres  ----------------------+
   slices / teams / games  (RLS: reads only via the views)

Cloudflare Pages serves site/ on push to main. No build step, no data in the repo.
```

## One-time setup

**1. Create the tables.** Either paste `supabase/schema.sql` into the SQL editor
(`pbcopy < supabase/schema.sql`), or add the connection string as a repository secret
`SUPABASE_DB_URL` and run the **schema** workflow from the Actions tab. Both apply the same
idempotent file: three tables, two views, and a select grant for `anon` on the views only. The
tables themselves stay closed to the browser.

**2. Fill in the read key.** In `site/config.js`, set `url` and `anonKey` from
*Project Settings → API* (older dashboards) or *Project Settings → API Keys* (newer ones, which
call the same two things **publishable** and **secret**). Take the key marked `anon` /
`publishable` / `sb_publishable_…`, plus the Project URL from the same page. That key is public
by design; row level security is what limits it. Commit that change — it is the only
secret-shaped value that belongs in the repo.

**3. Give Actions the write key.** In GitHub *Settings → Secrets and variables → Actions*, add:

| secret | value |
| --- | --- |
| `SUPABASE_URL` | `https://<project-ref>.supabase.co` |
| `SUPABASE_SERVICE_KEY` | the **service_role** key (newer dashboards: **secret** / `sb_secret_…`) |

These are **repository** secrets, not environment secrets: the `build` job in
`.github/workflows/nightly.yml` declares no `environment:`, so secrets scoped to one would not
be visible to it and the publish step would fail asking for them. Switch to environment secrets
only if you also add `environment: production` to that job, which buys an approval gate you
probably do not want for an unattended nightly run.

The service role key bypasses RLS, so it must never appear in the repo, the site, or a chat
message. It is only ever read from the environment by `publish_supabase.py`.

**4. Point Cloudflare Pages at the repo.** *Workers & Pages → Create → Pages → Connect to Git*,
pick this repo, and set:

| setting | value |
| --- | --- |
| Framework preset | None |
| Build command | `exit 0` |
| Build output directory | `site` |
| Root directory | *(leave blank)* |

`exit 0` is deliberate: the page fetches its numbers at runtime, so there is nothing to build,
and Cloudflare's image does not need Python or `make`. Every push to `main` redeploys the four
files; the nightly data refresh reaches users without a deploy.

## Key hygiene

Two keys, two very different lifetimes:

| key | lives in | exposed by design? |
| --- | --- | --- |
| publishable / anon | `site/config.js`, committed | yes — it ships to every browser |
| secret / service_role | GitHub Actions secrets only | no — it bypasses row level security |

A private repo is not a secret store: anything committed stays in the git history that every
future clone and fork carries, and removing it later means rewriting history. Cloudflare does
not need the secret either — the site is static and the secret is only used by the nightly
workflow.

If a secret key is ever pasted into a chat, an issue, a log, or a commit, rotate it in the
dashboard (*Project Settings → API Keys → rotate*) and update the `SUPABASE_SERVICE_KEY`
secret. Rotating takes seconds and costs nothing; assuming nobody read it does not.

`tests/test_config.py` fails the build if a secret key value ever reaches `site/`.

## Day to day

```bash
make all                       # build the JSON locally
make publish-dry               # show the rows that would be sent
SUPABASE_URL=... SUPABASE_SERVICE_KEY=... make publish
```

A nightly run replaces a slice's rows rather than merging, so a team that leaves the region does
not linger, and the `games` table is rewritten per season and sport so deleted fixtures
disappear.

## What can go wrong

- **Empty site, no error.** `site/config.js` still has the placeholder URL, so the page fell
  back to `site/data/`, which does not exist on Pages. Fill in the URL and key.
- **404 from `/rest/v1/slice_index`.** The schema has not been run, or the views were not
  granted to `anon`.
- **A nightly run goes red at "Publish to Supabase".** The secrets are missing or the service
  key was rotated. The workflow already opens an issue titled *Nightly pipeline failed*.
- **Numbers look stale on the site but correct locally.** Check the `updated_at` on `slices`;
  the browser is reading Supabase, not the files in `site/data/`.

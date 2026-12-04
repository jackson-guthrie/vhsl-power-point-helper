# Hosting: Supabase for the data, Cloudflare for the app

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

Cloudflare serves site/ as a Worker with static assets. No build step, no data in the repo.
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

**4. Deploy the four files.** `wrangler.toml` already points at `site/`:

```bash
npx wrangler deploy
```

That is the whole deployment — no build, no Python, no environment variables. The page fetches
its numbers at runtime, so a data refresh never needs a redeploy. If you would rather deploy
from Git, connect the repo as a Worker (build command `exit 0`, assets directory `site`) or as a
Pages project with the same two settings; both serve the identical files.

## A URL a school firewall will not block

`*.workers.dev` is a shared suffix that a lot of school and district filters categorise as
unknown or newly registered, and there is nothing you can do inside Cloudflare to change how that
suffix is rated. The fix is to serve the same Worker from a domain you control:

1. Add the domain as a zone in this Cloudflare account (Cloudflare Registrar, or point an existing
   domain's nameservers at Cloudflare).
2. Workers & Pages → the `vhsl-power-point-helper` worker → **Settings → Domains & Routes →
   Add → Custom domain** → `powerpoints.yourdomain.org` (any name you like).
3. Wait for the certificate — a minute or two. DNS and TLS are handled for you, and the
   `workers.dev` address keeps working.

Nothing in the site needs to change: every fetch is relative, and Supabase allows the new origin
by default. Pick a plain, descriptive hostname; something like `powerpoints.<district-domain>` is
easier to get allowlisted than anything with "vpn", "proxy" or "hack" in it.

If the filter still refuses it, the remaining step is a recategorisation request to whichever
vendor runs the blocklist — they need the exact domain and a one-line description of the site.
That is a support ticket with the vendor, not a Cloudflare setting.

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

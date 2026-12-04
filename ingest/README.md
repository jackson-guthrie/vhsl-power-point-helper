# Ingest

Two things live here.

## 1. `load.py` — the door that is open

Reads `data/inbox/*.csv` and writes canonical games. This is how data arrives today, and
it is the path a scorekeeper or AD uses. See `data/inbox/README.md`.

## 2. `permissions.py` — the door that is locked

No adapter exists, and this module is why that is enforced rather than remembered. Any
future automated source must:

1. appear in `sources.json` with `granted_by` and `reference` filled in — a real written
   permission, quoted with enough detail that someone else could check it;
2. pass its own `robots.txt` at request time (`fetch` checks it every call, and treats an
   unreachable robots.txt as `Disallow: /`);
3. fetch through `fetch()`, which is the only network call in the repo and adds an honest
   User-Agent, a 20s timeout and a 1 req/sec floor per host.

Audit what is registered:

```
python3 -m ingest.permissions
```

Today it prints `no sources registered`. That is the correct state.

### The three lawful routes, cheapest first

| route | what it takes | nightly automation |
| --- | --- | --- |
| CSV from an AD / coach export | someone with an ArbiterSports account exports their own schedule report | no |
| Your own district's data | PWCS publishes schedules per school; if the district offers an export, that is a permission in hand | yes, if they say so |
| Written permission from a vendor | one email granting use of public schedules in a free, non-commercial, open-source project | yes |

Everything else — arbiterlive.com, maxpreps.com, vhsl.org — is disallowed by robots.txt
(`vhsl.org` allows only named crawlers; `maxpreps.com` disallows `/team/`, `/school/` and
`/contest/`), and Arbiter's terms require prior written consent to copy anything. So the
project does not fetch them, and shipping code that did would be the one thing that turns
this from a useful public tool into a hostile one.

If you get a grant, add the source to `sources.json`, write `adapters/<name>.py` that
calls `fetch()`, and quote the permission in the adapter's docstring.

### Never impersonate a crawler

Presenting `Googlebot` or `RavenCrawler` in the User-Agent to get past a `Disallow` rule is
not a grey area. Virginia's computer trespass statute (§18.2-152.4) is built on
"intentionally deceptive means"; the CFAA's "without authorization" prong is about
deception too; and the browser-facing effect is that the lying string sits in this public
repository as evidence. `ingest/permissions.py` documents this and
`tests/test_permissions.py` fails if the constant ever changes to a crawler identity.

### The permission email

Short, specific, and easy to say yes to:

> Subject: Permission to use published schedules/results in a free, open-source VHSL tool
>
> I maintain an open-source (MIT) project that recomputes VHSL power-point ratings for
> Region 6B from public schedules and results, so schools and families can see the
> arithmetic behind a ranking. It is free, non-commercial, unaffiliated, and it publishes
> no roster or student data — only school-level schedules and final scores.
>
> May I fetch [specific URLs / the public schedule pages for these schools] on a nightly
> basis, at no more than one request per second, with a User-Agent identifying the project
> and a contact address? I am happy to link to you as the source, to stop on request, and
> to work within any rate limit you set.
>
> [name, project URL, contact]

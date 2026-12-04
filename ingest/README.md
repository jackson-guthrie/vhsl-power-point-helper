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

### The partner API (checked, August 2026)

`https://partner.arbitersports.com/index.html` is a Swagger UI page, and its **Authorize**
button is a paste box for a JWT you are supposed to already have — not a login and not a
signup. From the published spec (`/swagger/v1/swagger.json`):

- one security scheme: `type: apiKey`, `in: header`, `name: Authorization`, "JWT
  Authorization header using the Bearer scheme";
- `security: [{Bearer: []}]` applies globally — **no endpoint** declares `security: []`,
  so nothing is anonymous;
- there is **no token, login, or auth path** in the spec, which means tokens are issued out
  of band, by Arbiter, to an account;
- confirmed live: `GET /api/School/GetAllSchools?StateAbbreviation=VA` returns **401**
  without a token;
- the `info.license: MIT` on that page is the licence field of the **spec document**
  (Swagger's boilerplate), not a licence for the data. It grants nothing.

Access is a partner agreement with an account attached, and the data you can read is
scoped to that account's groups and schools — `GetGames` filters by `GroupIds`/`SchoolIds`,
so a token for one school returns that school's games, not the region. The contact on the
spec is `a sales address`, which tells you what kind of conversation it is: a
customer/vendor one, not a developer signup.

If you want to ask anyway, the specific ask that is easiest to say yes to is a
**read-only token scoped to Region 6B, at a stated rate limit**, from a district that
already pays for the product — the district is the customer of record, and you are the
person maintaining a tool for it.

### The permission email

Short, warm, and easy to say yes to — and it offers them a cheaper option than the one you
are asking for, so "no" is not the only alternative to "yes".

> **Subject:** Permission to read published schedules for a personal hobby project
>
> Hello —
>
> I'm a Virginia high school sports fan working on a personal hobby project: a small
> open-source notebook that recomputes VHSL power-point averages from schedules and final
> scores. It's for my own curiosity — I like being able to check the arithmetic behind a
> ranking instead of taking an average on faith — and it's how I'm learning my way around
> software. It isn't a product: nothing is sold, there are no ads or subscriptions, and I'm
> not building a competing service.
>
> [project URL]
>
> What I'd like to ask: may I read the public schedule pages for the Region 6B schools on a
> nightly basis? I'd send at most one request per second, outside peak hours, with a
> User-Agent that names the project and my email, and I'd cache each page for a week so
> repeat visits cost you nothing.
>
> If that's more than you'd like to give, I'd be just as happy with a monthly CSV export —
> or a plain no. I'll keep typing results in by hand either way, which is what I do today,
> and I won't take it personally.
>
> So you know what you'd be saying yes to: the project stores school schedules and final
> scores only — no rosters, no player names, no student information — and it publishes only
> the averages it computes itself. I'd credit you as the source, take it down if you asked,
> and stay inside any limit you set.
>
> Thanks for considering it,
> [name, email, project URL]

Two things worth keeping in it: the offer of a **monthly CSV** (a yes that costs them
nothing), and an explicit **"a no is fine"**. Both make the request read as a person asking
a favour rather than a company probing a rival.

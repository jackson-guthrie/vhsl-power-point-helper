# Ingest

Two things live here.

## 1. `load.py` — the door that is open

Reads `data/inbox/*.csv` and writes canonical games. This is how data arrives today, and
it is the path a hand-kept spreadsheet uses. See `data/inbox/README.md`.

## 1a. `reconcile.py` — the seam that keeps one source from owning the pipeline

No single permitted source covers every sport, so nothing downstream may assume one does.
Each adapter writes `data/inbox/<sport>/raw/<source>.csv`; `reconcile.py` picks one row
per game by an explicit precedence order and records disagreements in
`data/conflicts.json` rather than silently resolving them:

```
python3 -m ingest.reconcile --inbox data/inbox/football --precedence ad-export novasportslive
```

The merged result is `<inbox>/games.csv`, which is all `load.py` ever sees. Adding a
second source is a CSV drop plus one name in the precedence list, not a code change.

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
| CSV you type or keep yourself | a spreadsheet of results, any column names | no |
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

Write it like a person with one ask, not like a proposal. Short sentences, no bullet lists,
no three-part symmetry, no em-dashes. And one concrete detail about why *you* care that
only you could have written. That line is the difference between an email and a template.

> **Subject:** Question about your 6B baseball schedule pages
>
> Hi,
>
> Not sure who handles this, so sorry if it's the wrong inbox.
>
> I've been building a small side project for myself, a script that works out VHSL
> power-point averages for Region 6B baseball from schedules and final scores. Partly it's
> an excuse to get better at Python. Partly I just wanted to see the arithmetic for myself
> instead of trusting a number in a table.
>
> [ONE HONEST SENTENCE, IN YOUR OWN WORDS: you follow a school, your kid plays, you coach,
> you grew up in Woodbridge. Replace this and do not skip it.]
>
> Right now I type the scores in by hand from box scores. It works, but I'm always about a
> week behind.
>
> Would you mind if I pulled the public schedule pages for those 20 schools once a night?
> One request a second, after midnight, with a user agent that says who I am and how to
> reach me, and a link to what this is. I'd cache each page for a week so I'm not asking
> for the same thing twice.
>
> If that's a no, that's fine. A monthly CSV would do just as well. And if that's a no too,
> I'll keep typing.
>
> I don't sell anything and there's no product here, just me and a text file. I'd credit you
> as the source and stop if you asked. Happy to work inside whatever limits you want.
>
> Thanks,
> Jackson Guthrie
> https://www.linkedin.com/in/jacksonguthrie/

Three things must survive any edit: the monthly-CSV alternative, the explicit "a no is
fine", and that bracketed personal line. Drop the personal line and it's a template again.

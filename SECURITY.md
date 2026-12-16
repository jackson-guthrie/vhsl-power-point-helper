# Security policy

This repository publishes a static page (Cloudflare Pages) backed by two read-only Supabase
views. It has no login, no cookies, no user input, and no server code of its own.

## Reporting a vulnerability

Open a private security advisory through GitHub's **Security → Report a vulnerability** on this
repository. Please do not open a public issue for anything that could be abused before it is
fixed.

Include the page or URL, what you did, and what you observed. A reply comes within a few days.

## What is intentionally public

- `site/config.js` carries the Supabase **publishable** key. It ships to every browser by
  design. What it can read is limited to the `slice_index` and `slice_documents` views by
  row-level security; the tables themselves return nothing and reject writes.
- Every game result, rating, school name and mascot is public high-school sports data.
- The service key that publishes data exists only as a GitHub Actions secret. It is never in
  this repository, the site, or an issue.

## In scope

- Anything that lets a visitor change data, read more than the two views, or act as the
  publisher.
- Script injection through the page (recorded score, school name, mascot, rule text).
- The crawlers: they fetch only the two sources named in `ingest/sources.json`, through one
  gate (`ingest/permissions.py`) that checks robots.txt and the recorded permission first.

## Not in scope

- The accuracy of a rating, or a region whose rule is marked `verified: false`.
- Missing coverage for a school, sport, or season.
- Reports that only restate the public publishable key or the public data.

"""Check the deployed site the way a reader would: is it current, and does every page resolve?

Run after a deploy. It answers the two questions a screenshot answers, without a browser:

  1. Are the served assets the ones in this checkout? (a stale deploy is the failure that
     silently shows an old table)
  2. Does every slice in the index resolve to a document whose team count matches, and does a
     slice with no table explain itself?

The page is a single-page app, so there is no HTML to parse: the data comes from Supabase via
the publishable key in the served config.js, which is what the browser would use.
"""

import hashlib
import json
import re
import sys
import time
import urllib.parse
import urllib.request

SITE = "https://powerpointsva.com"
# Cloudflare rejects /index.html; the file is served at the root.
ASSETS = {"index.html": "/", "app.js": "/app.js", "style.css": "/style.css", "config.js": "/config.js"}


def get(url, headers=None):
    request = urllib.request.Request(url, headers=headers or {"User-Agent": "vhsl-live-check/1"})
    with urllib.request.urlopen(request, timeout=25) as response:
        return response.read()


# Cloudflare appends its analytics beacon to served HTML, so compare with the edge out.
EDGE_INJECTION = re.compile(rb"<script[^>]*static\.cloudflareinsights\.com[^>]*></script>\s*")


def digest(body):
    return hashlib.sha256(EDGE_INJECTION.sub(b"", body)).hexdigest()[:12]


def api(base, key, path, **query):
    url = "%s/rest/v1/%s?%s" % (base, path, urllib.parse.urlencode(query))
    body = get(url, {"apikey": key, "Authorization": "Bearer " + key})
    return json.loads(body)


def main():
    problems = []

    # Cloudflare's edge can hold an old asset after a deploy; a query string reads the
    # origin, which is what the next visitor will get once the cache expires.
    bust = "?v=%d" % int(time.time())
    for name, path in ASSETS.items():
        try:
            with open("site/" + name, "rb") as handle:
                local = handle.read()
        except FileNotFoundError:
            continue
        live = get(SITE + path + bust)
        if digest(live) != digest(local):
            problems.append("%s is stale: live %s, repo %s" % (name, digest(live), digest(local)))

    config = get("%s/config.js" % SITE).decode("utf-8")
    base = (re.search(r'url:\s*"([^"]*)"', config) or [None, ""])[1]
    key = (re.search(r'anonKey:\s*"([^"]*)"', config) or [None, ""])[1]
    if not base or not key:
        problems.append("served config.js has no Supabase url/anonKey")
        return report(problems, [])

    index = api(base, key, "slice_index", select="season,sport,region,rated_teams", order="season,sport,region")
    rows = []
    for slice_ in index:
        document = api(
            base, key, "slice_documents",
            select="document",
            season="eq." + slice_["season"], sport="eq." + slice_["sport"],
            region="eq." + slice_["region"],
        )
        if not document:
            problems.append("%s %s %s: no document" % (slice_["season"], slice_["sport"], slice_["region"]))
            continue
        inner = document[0]["document"]
        teams = inner.get("teams", [])
        rows.append((slice_["season"], slice_["sport"], slice_["region"], len(teams)))
        rated = [team for team in teams if team.get("rating") is not None]
        if len(rated) != slice_["rated_teams"]:
            problems.append(
                "%s %s %s: index says %s rated, document has %d rated of %d"
                % (slice_["season"], slice_["sport"], slice_["region"],
                   slice_["rated_teams"], len(rated), len(teams))
            )
        if not teams and not (inner.get("rule") or {}).get("coverage"):
            problems.append(
                "%s %s %s: empty with no stated reason" % (slice_["season"], slice_["sport"], slice_["region"])
            )

    return report(problems, rows)


def report(problems, rows):
    for season, sport, region, count in rows:
        print("  %-8s %-9s %-3s %3d teams" % (season, sport, region, count))
    if problems:
        print("\nFAIL")
        for problem in problems:
            print("  - " + problem)
        return 1
    print("\nPASS: assets current, %d slices resolve" % len(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())

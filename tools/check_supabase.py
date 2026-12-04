"""Check that the views the site reads are actually there, before blaming the site.

    make check-cloud

Reads the URL and publishable key out of `site/config.js` unless given on the command line or
in SUPABASE_URL / SUPABASE_PUBLISHABLE_KEY. Prints what each step returned, so a missing schema
and an empty table look different.
"""

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

CONFIG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "site", "config.js")


def from_config():
    if not os.path.exists(CONFIG):
        return "", ""
    with open(CONFIG, encoding="utf-8") as fh:
        text = fh.read()
    url = re.search(r'url:\s*"([^"]*)"', text)
    key = re.search(r'anonKey:\s*"([^"]*)"', text)
    return (url.group(1) if url else ""), (key.group(1) if key else "")


def get(url, key, path, params):
    query = "&".join("%s=%s" % (k, urllib.parse.quote(str(v))) for k, v in params.items())
    request = urllib.request.Request(
        "%s/rest/v1/%s?%s" % (url.rstrip("/"), path, query),
        headers={"apikey": key, "Authorization": "Bearer " + key},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8", "replace"))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    config_url, config_key = from_config()
    parser.add_argument("--url", default=os.environ.get("SUPABASE_URL") or config_url)
    parser.add_argument("--key", default=os.environ.get("SUPABASE_PUBLISHABLE_KEY") or config_key)
    args = parser.parse_args(argv)

    if not (args.url and args.key):
        print("no URL or publishable key: fill site/config.js", file=sys.stderr)
        return 1
    print("project: %s" % args.url)

    try:
        slices = get(args.url, args.key, "slice_index", {"select": "*"})
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", "replace")
        if "PGRST205" in body or error.code == 404:
            print("slice_index is missing: run supabase/schema.sql in the SQL editor")
        elif error.code in (401, 403):
            print("slice_index refused the key: check the publishable key, and that the views "
                  "are granted to anon")
        else:
            print("slice_index -> HTTP %s: %s" % (error.code, body[:300]))
        return 1

    print("slice_index: %d slice(s)" % len(slices))
    for slice_ in slices:
        print("  %s %s %s - %d teams" % (slice_["season"], slice_["sport"], slice_["region"],
                                         slice_["rated_teams"]))
    if not slices:
        print("the tables are empty: run the nightly workflow, or make publish")

    ready = [s for s in slices if s["rated_teams"]]
    if not ready:
        return 0
    first = ready[0]
    rows = get(args.url, args.key, "slice_documents", {
        "select": "document",
        "season": "eq." + first["season"],
        "sport": "eq." + first["sport"],
        "region": "eq." + first["region"],
    })
    if not rows:
        print("slice_documents returned nothing for %s %s: the view and the tables disagree"
              % (first["season"], first["sport"]))
        return 1
    document = rows[0]["document"]
    print("document: %d teams, %d games, as of %s"
          % (len(document["teams"]), document["games_counted"], document["as_of"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())

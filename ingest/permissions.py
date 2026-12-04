"""Permission and robots gate for any future automated source.

Never present a search-engine or other crawler identity. Impersonating Googlebot to get
past a Disallow rule is the difference between a contract dispute and a criminal one:
Virginia's computer trespass statute turns on "intentionally deceptive means"
(Va. Code §18.2-152.4), and the CFAA's "without authorization" prong has always been
about deception, not politeness.

Nothing in this project fetches a vendor site today, and this module is why that stays
true by construction rather than by intention: an adapter cannot make a request without
calling `fetch`, and `fetch` refuses unless the source has written permission recorded in
`sources.json` AND its robots.txt allows the URL.

Audit the registry with: python3 -m ingest.permissions
"""

import json
import sys
import time
import urllib.parse
import urllib.request
from urllib.robotparser import RobotFileParser

USER_AGENT = (
    "vhsl-power-point-helper/0.1 "
    "(+https://github.com/jackson-guthrie/vhsl-power-point-helper; contact: https://www.linkedin.com/in/jacksonguthrie/)"
)
MIN_INTERVAL_SECONDS = 1.0
_last_request = {}


def load_sources(path="ingest/sources.json"):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)["sources"]


def require_permission(source):
    """A source is usable only with a named grant on file. No grant, no request."""
    permission = source.get("permission") or {}
    if not permission.get("granted_by") or not permission.get("reference"):
        raise PermissionError(
            "source %r has no written permission on file; add granted_by and reference "
            "to ingest/sources.json only after you actually have them" % source.get("name")
        )


def robots_allows(url, robots_text):
    parser = RobotFileParser()
    parser.parse(robots_text.splitlines())
    return parser.can_fetch(USER_AGENT, url)


def fetch(url, source, robots_loader=None, opener=None):
    """The only network call in this project. Every guard runs before it."""
    require_permission(source)

    host = urllib.parse.urlsplit(url).netloc
    robots_loader = robots_loader or _load_robots
    if not robots_allows(url, robots_loader(host)):
        raise PermissionError("robots.txt disallows %s for %s" % (url, USER_AGENT))

    wait = MIN_INTERVAL_SECONDS - (time.monotonic() - _last_request.get(host, 0.0))
    if wait > 0:
        time.sleep(wait)
    _last_request[host] = time.monotonic()

    opener = opener or urllib.request.urlopen
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with opener(request, timeout=20) as response:
        return response.read().decode("utf-8", "replace")


def _load_robots(host):
    request = urllib.request.Request(
        "https://%s/robots.txt" % host, headers={"User-Agent": USER_AGENT}
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.read().decode("utf-8", "replace")
    except OSError:
        # An unreachable robots.txt is not permission. Fail closed.
        return "User-agent: *\nDisallow: /\n"


def audit(path="ingest/sources.json"):
    sources = load_sources(path)
    if not sources:
        print("no sources registered - data comes from data/inbox/*.csv only")
        return 0
    for source in sources:
        status = "ENABLED" if source.get("enabled") else "disabled"
        permission = source.get("permission") or {}
        grant = permission.get("reference") or "NO PERMISSION ON FILE"
        print("%-14s %-9s %-40s %s" % (status, source.get("name"), grant, source.get("base_url")))
    return 0


if __name__ == "__main__":
    sys.exit(audit())

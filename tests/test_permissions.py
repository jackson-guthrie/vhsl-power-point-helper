"""The permission gate must fail closed. These tests never touch the network."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ingest.permissions import fetch, require_permission, robots_allows  # noqa: E402

GRANTED = {
    "name": "example",
    "base_url": "https://example.org",
    "permission": {"granted_by": "Someone", "reference": "email 2026-01-01"},
}
UNGRANTED = {"name": "example", "base_url": "https://example.org", "permission": {}}
ALLOW_ALL = "User-agent: *\nAllow: /\n"
DISALLOW_ALL = "User-agent: *\nDisallow: /\n"


class GateTest(unittest.TestCase):
    def test_source_without_written_permission_is_refused(self):
        with self.assertRaises(PermissionError) as caught:
            require_permission(UNGRANTED)
        self.assertIn("no written permission", str(caught.exception))

    def test_half_a_grant_is_not_a_grant(self):
        with self.assertRaises(PermissionError):
            require_permission({"name": "x", "permission": {"granted_by": "Someone"}})

    def test_robots_disallow_all_blocks_every_path(self):
        self.assertFalse(robots_allows("https://arbiterlive.com/anything", DISALLOW_ALL))
        self.assertTrue(robots_allows("https://example.org/x", ALLOW_ALL))

    def test_fetch_refuses_before_opening_a_connection(self):
        called = []
        with self.assertRaises(PermissionError):
            fetch(
                "https://example.org/x",
                UNGRANTED,
                robots_loader=lambda host: ALLOW_ALL,
                opener=lambda *a, **k: called.append(1),
            )
        self.assertEqual(called, [])

    def test_fetch_refuses_when_robots_disallows(self):
        called = []
        with self.assertRaises(PermissionError) as caught:
            fetch(
                "https://example.org/x",
                GRANTED,
                robots_loader=lambda host: DISALLOW_ALL,
                opener=lambda *a, **k: called.append(1),
            )
        self.assertIn("robots.txt disallows", str(caught.exception))
        self.assertEqual(called, [])

    def test_fetch_identifies_itself_when_permitted(self):
        seen = {}

        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def read(self):
                return b"ok"

        def opener(request, timeout=None):
            seen["agent"] = request.get_header("User-agent")
            seen["timeout"] = timeout
            return Response()

        body = fetch(
            "https://example.org/x",
            GRANTED,
            robots_loader=lambda host: ALLOW_ALL,
            opener=opener,
        )
        self.assertEqual(body, "ok")
        self.assertIn("vhsl-power-point-helper", seen["agent"])
        self.assertEqual(seen["timeout"], 20)

    def test_user_agent_never_impersonates_a_crawler(self):
        # Swapping this constant for "Googlebot" is the one change that would turn a
        # contract problem into a criminal one under Va. Code 18.2-152.4.
        from ingest import permissions

        lowered = permissions.USER_AGENT.lower()
        for identity in ("googlebot", "ravenscrawler", "bingbot", "mozilla/"):
            self.assertNotIn(identity, lowered)


if __name__ == "__main__":
    unittest.main()

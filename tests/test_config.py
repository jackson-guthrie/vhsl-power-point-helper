"""The site is public: nothing shipped in it may carry a write credential."""

import base64
import json
import os
import re
import unittest

SITE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "site")


def files(root=SITE):
    for base, _, names in os.walk(root):
        for name in names:
            if name.endswith((".js", ".html", ".css", ".json")):
                yield os.path.join(base, name)


def jwt_role(token):
    """The role claim of a Supabase JWT, or None if this is not a JWT."""
    parts = token.split(".")
    if len(parts) != 3:
        return None
    try:
        payload = parts[1] + "=" * (-len(parts[1]) % 4)
        return json.loads(base64.urlsafe_b64decode(payload)).get("role")
    except Exception:  # noqa: BLE001 - any malformed token is simply not a JWT we care about
        return None


class ShippedConfigTest(unittest.TestCase):
    def test_no_secret_key_is_shipped(self):
        offenders = []
        for path in files():
            with open(path, encoding="utf-8", errors="replace") as fh:
                text = fh.read()
            # Match key values, not prose: a comment may name the thing it forbids.
            if re.search(r"sb_secret_[A-Za-z0-9_-]{8,}", text):
                offenders.append(os.path.relpath(path, SITE))
            for token in re.findall(r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}", text):
                if jwt_role(token) == "service_role":
                    offenders.append(os.path.relpath(path, SITE))
        self.assertEqual(offenders, [], "a service key is committed to the site, rotate it")

    def test_read_key_is_publishable_when_set(self):
        with open(os.path.join(SITE, "config.js"), encoding="utf-8") as fh:
            text = fh.read()
        match = re.search(r'anonKey:\s*"([^"]*)"', text)
        key = match.group(1) if match else ""
        if key:
            self.assertTrue(
                key.startswith("sb_publishable_") or jwt_role(key) in ("anon", None),
                "config.js must hold the publishable/anon key",
            )


if __name__ == "__main__":
    unittest.main()

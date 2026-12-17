"""Refuse to commit a secret, a private key, or a personal address.

Runs over every tracked file and over the working tree, so a secret added anywhere fails the
test before it can be pushed. Allow-listed values are the publishable key (public by design,
protected by row-level security) and third-party addresses printed in vendor documentation.
"""

import base64
import json
import os
import re
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PATTERNS = {
    "supabase secret key": re.compile(r"sb_secret_[A-Za-z0-9_-]{8,}"),
    "github token": re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})"),
    "private key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "aws key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "slack token": re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),
}

JWTs = re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")
EMAILS = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
# No address ships: the publishable Supabase key is the only credential, and it is not an email.
EMAIL_ALLOW = set()


def tracked_files():
    out = subprocess.run(
        ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout
    return [line for line in out.splitlines() if line]


class SecretScanTest(unittest.TestCase):
    def test_no_secret_or_personal_address_is_tracked(self):
        offenders = []
        for rel in tracked_files():
            try:
                with open(os.path.join(ROOT, rel), encoding="utf-8") as handle:
                    text = handle.read()
            except (UnicodeDecodeError, FileNotFoundError):
                continue
            for label, pattern in PATTERNS.items():
                if pattern.search(text):
                    offenders.append("%s: %s" % (rel, label))
            for email in EMAILS.findall(text):
                if email not in EMAIL_ALLOW and not email.endswith("users.noreply.github.com"):
                    offenders.append("%s: email %s" % (rel, email))
            for token in JWTs.findall(text):
                try:
                    payload = token.split(".")[1]
                    payload += "=" * (-len(payload) % 4)
                    claims = json.loads(base64.urlsafe_b64decode(payload))
                except Exception:
                    continue
                if claims.get("role") == "service_role":
                    offenders.append("%s: service_role JWT" % rel)
        self.assertEqual(offenders, [])


if __name__ == "__main__":
    unittest.main()

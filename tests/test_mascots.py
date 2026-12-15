"""Mascot history: a rename is a new entry, a same-season disagreement is a correction."""

import unittest

from tools.build_mascots import merge


class MergeTest(unittest.TestCase):
    def test_rename_closes_the_previous_entry(self):
        doc = {}
        merge(doc, {"atlee": "Indians"}, "2026-27", "2026-12-06")
        merge(doc, {"atlee": "Raiders"}, "2028-29", "2028-12-06")
        entries = doc["schools"]["atlee"]
        self.assertEqual([e["mascot"] for e in entries], ["Indians", "Raiders"])
        self.assertEqual(entries[0]["to"], "2028-29")
        self.assertIsNone(entries[1]["to"])

    def test_two_sources_in_one_season_do_not_invent_a_rename(self):
        doc = {}
        merge(doc, {"lightridge": "Bolts"}, "2026-27", "2026-12-06")
        merge(doc, {"lightridge": "Lightning"}, "2026-27", "2026-12-06")
        entries = doc["schools"]["lightridge"]
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["mascot"], "Lightning")

    def test_same_value_again_writes_nothing(self):
        doc = {}
        merge(doc, {"woodbridge": "Vikings"}, "2026-27", "2026-12-06")
        added, changed = merge(doc, {"woodbridge": "Vikings"}, "2026-27", "2026-12-07")
        self.assertEqual((added, changed), (0, []))
        self.assertEqual(len(doc["schools"]["woodbridge"]), 1)


class OutageTest(unittest.TestCase):
    """A 503 from the source must not fail the nightly; the file keeps what it had."""

    def test_source_outage_keeps_the_existing_file(self):
        import json
        import os
        import tempfile

        import tools.build_mascots as build

        original = build.fetch
        build.fetch = lambda *a, **k: (_ for _ in ()).throw(
            PermissionError("robots.txt disallows https://www.novasportslive.com/football")
        )
        try:
            path = os.path.join(tempfile.mkdtemp(), "mascots.json")
            with open(path, "w", encoding="utf-8") as handle:
                json.dump({"schools": {"woodbridge": [
                    {"mascot": "Vikings", "from": "2026-27", "to": None}]}}, handle)
            self.assertEqual(build.main(["--season", "2026-27", "--out", path]), 0)
            with open(path, encoding="utf-8") as handle:
                kept = json.load(handle)["schools"]["woodbridge"][0]["mascot"]
            self.assertEqual(kept, "Vikings")
        finally:
            build.fetch = original


if __name__ == "__main__":
    unittest.main()

"""Reconciliation is the seam that keeps the pipeline from depending on one source."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ingest.reconcile import game_key, merge  # noqa: E402


def row(date, home, away, hs, as_, source="novasportslive"):
    return {
        "date": date,
        "sport": "football",
        "season": "2026-27",
        "level": "varsity",
        "home_school": home,
        "away_school": away,
        "home_score": str(hs),
        "away_score": str(as_),
        "status": "final",
        "source": source,
        "source_url": "",
    }


class MergeTest(unittest.TestCase):
    def test_one_row_per_game(self):
        rows = [row("2026-09-18", "gar-field", "battlefield", 23, 38),
                row("2026-09-18", "gar-field", "battlefield", 23, 38, source="ad-export")]
        merged, conflicts = merge(rows, ["ad-export", "novasportslive"])
        self.assertEqual(len(merged), 1)
        self.assertEqual(conflicts, [])

    def test_disagreement_is_recorded_not_hidden(self):
        rows = [row("2026-09-18", "gar-field", "battlefield", 23, 38),
                row("2026-09-18", "gar-field", "battlefield", 24, 38, source="ad-export")]
        merged, conflicts = merge(rows, ["ad-export", "novasportslive"])
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]["home_score"], "24")   # precedence wins
        self.assertEqual(len(conflicts), 1)
        self.assertEqual(conflicts[0]["kept"], "ad-export")
        self.assertEqual({s["source"] for s in conflicts[0]["sources"]},
                         {"ad-export", "novasportslive"})

    def test_precedence_order_is_respected_either_way(self):
        rows = [row("2026-09-18", "a", "b", 1, 0),
                row("2026-09-18", "a", "b", 2, 0, source="ad-export")]
        merged, _ = merge(rows, ["novasportslive", "ad-export"])
        self.assertEqual(merged[0]["home_score"], "1")

    def test_unknown_source_ranks_last(self):
        rows = [row("2026-09-18", "a", "b", 1, 0, source="mystery"),
                row("2026-09-18", "a", "b", 2, 0)]
        merged, _ = merge(rows, ["novasportslive"])
        self.assertEqual(merged[0]["home_score"], "2")

    def test_output_is_deterministic(self):
        rows = [row("2026-09-18", "b", "a", 1, 0), row("2026-09-11", "a", "c", 0, 1)]
        first, _ = merge(rows, ["novasportslive"])
        second, _ = merge(list(reversed(rows)), ["novasportslive"])
        self.assertEqual([game_key(r) for r in first], [game_key(r) for r in second])

    def test_a_game_only_one_source_has_is_kept(self):
        rows = [row("2026-09-18", "a", "b", 1, 0),
                row("2026-09-25", "a", "c", 2, 0, source="ad-export")]
        merged, conflicts = merge(rows, ["ad-export", "novasportslive"])
        self.assertEqual(len(merged), 2)
        self.assertEqual(conflicts, [])


if __name__ == "__main__":
    unittest.main()

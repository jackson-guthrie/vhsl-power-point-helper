"""Rating engine + loader tests. No network, no filesystem outside tmp."""

import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ingest.load import build_games  # noqa: E402
from rating.build import check  # noqa: E402
from rating.engine import points_for, rate  # noqa: E402

RULE = {
    "season": "2024-25",
    "sport": "baseball",
    "region": "6B",
    "family": "class_flat",
    "verified": False,
    "qualifiers": 2,
    "district_game": {"win": 6, "tie": 4, "loss": 3},
    "non_district": {"win_by_class": {"6": 6, "5": 5, "4": 4, "3": 3, "2": 2, "1": 1}, "loss": 3, "tie_offset": 1},
}

ALIGNMENT = {
    "schools": [
        {"id": "a", "name": "Alpha", "class": 6, "region": "6B", "district": "D1"},
        {"id": "b", "name": "Bravo", "class": 6, "region": "6B", "district": "D1"},
        {"id": "c", "name": "Charlie", "class": 5, "region": "6B", "district": "D2"},
        {"id": "d", "name": "Delta", "class": 6, "region": "6B", "district": "D2"},
    ]
}


def game(home, away, home_score, away_score, date="2025-04-01", status="final", is_district=False):
    return {
        "id": "%s-%s-%s" % (date, home, away),
        "date": date,
        "home": home,
        "away": away,
        "home_score": home_score,
        "away_score": away_score,
        "status": status,
        "is_district": is_district,
    }


class PointsTest(unittest.TestCase):
    def test_district_win_loss_tie(self):
        self.assertEqual(points_for(RULE, True, "win", 6)[0], 6)
        self.assertEqual(points_for(RULE, True, "loss", 6)[0], 3)
        self.assertEqual(points_for(RULE, True, "tie", 6)[0], 4)

    def test_non_district_win_scales_with_class(self):
        for opponent_class in range(1, 7):
            self.assertEqual(points_for(RULE, False, "win", opponent_class)[0], opponent_class)

    def test_non_district_loss_and_tie(self):
        self.assertEqual(points_for(RULE, False, "loss", 6)[0], 3)
        self.assertEqual(points_for(RULE, False, "tie", 6)[0], 4)


class RiderPointsTest(unittest.TestCase):
    """Region 6B football: flat base plus 2/1 rider on the opponent's win count."""

    RULE = {
        "season": "2026-27", "sport": "football", "region": "6B",
        "family": "flat_rider", "verified": False, "qualifiers": 8,
        "win": 26, "loss": 14, "rider": {"win": 2, "loss": 1, "tie": 1},
    }

    def test_win_over_four_win_opponent(self):
        total, base, rider, note = points_for(self.RULE, True, "win", 6, opponent_wins=4)
        self.assertEqual((total, base, rider), (34, 26, 8))
        self.assertEqual(note, "26 + 2×4")

    def test_loss_to_seven_win_opponent(self):
        total, base, rider, _ = points_for(self.RULE, True, "loss", 6, opponent_wins=7)
        self.assertEqual((total, base, rider), (21, 14, 7))

    def test_rider_uses_every_win_in_the_dataset(self):
        # Alpha beats Charlie (who has one other win) and loses to Delta (two wins).
        games = [
            game("a", "c", 10, 0, date="2025-09-01"),
            game("c", "d", 7, 0, date="2025-09-08"),
            game("d", "a", 5, 0, date="2025-09-15"),
            game("d", "b", 3, 0, date="2025-09-22"),
        ]
        ratings = rate(games, ALIGNMENT, self.RULE)
        alpha = {t["name"]: t for t in ratings["teams"]}["Alpha"]
        self.assertEqual(alpha["record"], {"wins": 1, "losses": 1, "ties": 0})
        # beat Charlie, who won once: 26 + 2; lost to Delta, who won twice: 14 + 2
        self.assertEqual(alpha["total_points"], 28 + 16)


class RateTest(unittest.TestCase):
    def test_district_game_credits_both_sides(self):
        ratings = rate([game("a", "b", 5, 2, is_district=True)], ALIGNMENT, RULE)
        by_name = {t["name"]: t for t in ratings["teams"]}
        self.assertEqual(by_name["Alpha"]["total_points"], 6)
        self.assertEqual(by_name["Bravo"]["total_points"], 3)
        self.assertEqual(by_name["Alpha"]["record"], {"wins": 1, "losses": 0, "ties": 0})

    def test_non_district_win_uses_opponent_class(self):
        ratings = rate([game("b", "c", 4, 1)], ALIGNMENT, RULE)
        alpha_side = {t["name"]: t for t in ratings["teams"]}["Bravo"]
        self.assertEqual(alpha_side["total_points"], 5)  # beat a Class 5 school

    def test_tie_game(self):
        ratings = rate([game("a", "b", 3, 3, is_district=True)], ALIGNMENT, RULE)
        self.assertEqual({t["name"]: t for t in ratings["teams"]}["Alpha"]["record"]["ties"], 1)

    def test_forfeit_counts_and_is_flagged(self):
        ratings = rate([game("a", "b", 7, 0, status="forfeit", is_district=True)], ALIGNMENT, RULE)
        alpha = {t["name"]: t for t in ratings["teams"]}["Alpha"]
        self.assertEqual(alpha["total_points"], 6)
        self.assertEqual(alpha["breakdown"][0]["note"], "forfeit")

    def test_canceled_and_postponed_do_not_count(self):
        games = [
            game("a", "b", 1, 0, status="canceled", is_district=True),
            game("a", "b", 0, 0, date="2025-04-02", status="postponed", is_district=True),
        ]
        ratings = rate(games, ALIGNMENT, RULE)
        alpha = {t["name"]: t for t in ratings["teams"]}["Alpha"]
        self.assertEqual(alpha["games_counted"], 0)
        self.assertIsNone(alpha["rating"])

    def test_rating_is_exact_two_place_decimal(self):
        # 8 district wins at 6 points: 48 / 8 = 6.00
        games = [game("a", "b", 6, 0, date="2025-04-%02d" % d, is_district=True) for d in range(1, 9)]
        alpha = {t["name"]: t for t in rate(games, ALIGNMENT, RULE)["teams"]}["Alpha"]
        self.assertEqual(alpha["total_points"], 48)
        self.assertEqual(str(alpha["rating"]), "6.00")

        # Same arithmetic as the 2026 Region 6B specimen: 8 wins + 1 loss at 26/14
        # over 9 games = 222 / 9 = 24.666... -> 24.67, not 24.66 (float division
        # and banker's rounding both get this wrong).
        ninth = game("b", "a", 5, 1, date="2025-04-09", is_district=True)
        rule = dict(RULE, district_game={"win": 26, "tie": 4, "loss": 14})
        alpha = {
            t["name"]: t
            for t in rate(games + [ninth], ALIGNMENT, rule)["teams"]
        }["Alpha"]
        self.assertEqual(alpha["total_points"], 222)
        self.assertEqual(str(alpha["rating"]), "24.67")

        charged = [game("a", "b", 6, 0, date="2025-04-%02d" % d, is_district=True) for d in range(1, 9)]
        charged[0] = game("a", "b", 0, 1, date="2025-04-01", is_district=True)
        rule = dict(RULE, district_game={"win": 26, "tie": 4, "loss": 14})
        alpha = {t["name"]: t for t in rate(charged, ALIGNMENT, rule)["teams"]}["Alpha"]
        self.assertEqual(alpha["total_points"], 7 * 26 + 14)  # 196
        self.assertEqual(str(alpha["rating"]), "24.50")

    def test_ranking_order_and_tie_flag(self):
        games = [
            game("a", "d", 1, 0, is_district=False),   # Alpha beats Class 6: 6 points
            game("b", "c", 1, 0, is_district=False),   # Bravo beats Class 5: 5 points
        ]
        teams = rate(games, ALIGNMENT, RULE)["teams"]
        self.assertEqual([t["rank"] for t in teams[:2]], [1, 2])
        self.assertEqual([t["name"] for t in teams[:2]], ["Alpha", "Bravo"])
        self.assertFalse(teams[0]["tie"])

    def test_games_before_season_start_do_not_count(self):
        rule = dict(RULE, counted_games_limit=10, season_start="2026-08-25")
        games = [
            game("a", "b", 3, 3, date="2026-08-13", is_district=True),   # scrimmage
            game("a", "b", 7, 0, date="2026-08-28", is_district=True),   # week 1
        ]
        teams = {t["name"]: t for t in rate(games, ALIGNMENT, rule)["teams"]}
        self.assertEqual(teams["Alpha"]["games_counted"], 1)
        self.assertEqual(teams["Alpha"]["record"]["ties"], 0)

    def test_cap_is_applied_per_team_not_per_game(self):
        rule = dict(RULE, counted_games_limit=1, season_start=None)
        games = [
            game("a", "b", 3, 0, date="2026-08-28", is_district=True),
            game("b", "c", 5, 0, date="2026-09-04", is_district=True),
        ]
        teams = {t["name"]: t for t in rate(games, ALIGNMENT, rule)["teams"]}
        self.assertEqual(teams["Alpha"]["games_counted"], 1)   # only game one
        self.assertEqual(teams["Bravo"]["games_counted"], 1)   # its first game, not two
        self.assertEqual(teams["Bravo"]["record"]["wins"], 0)  # the win came second

    def test_as_of_reproduces_a_mid_season_snapshot(self):
        games = [
            game("a", "b", 7, 0, date="2026-09-01", is_district=True),
            game("a", "b", 0, 7, date="2026-11-01", is_district=True),
        ]
        before = {t["name"]: t for t in rate(games, ALIGNMENT, RULE, as_of="2026-09-15")["teams"]}["Alpha"]
        after = {t["name"]: t for t in rate(games, ALIGNMENT, RULE)["teams"]}["Alpha"]
        self.assertEqual(before["games_counted"], 1)
        self.assertEqual(before["record"], {"wins": 1, "losses": 0, "ties": 0})
        self.assertEqual(after["record"], {"wins": 1, "losses": 1, "ties": 0})

    def test_opponent_with_a_partial_season_is_flagged(self):
        """A one-sided record is a floor, not a total: the flag has to fire."""
        rule = dict(RULE, counted_games_limit=10)
        games = [game("a", "b", 7, 0), game("b", "c", 7, 0)]
        teams = {t["name"]: t for t in rate(games, ALIGNMENT, rule)["teams"]}
        self.assertTrue(teams["Alpha"]["breakdown"][0]["opponent_unresolved"])
        self.assertTrue(teams["Alpha"]["provisional"])

    def test_equal_ratings_are_flagged_as_tied(self):
        games = [
            game("a", "d", 1, 0, is_district=False),
            game("b", "d", 1, 0, date="2025-04-02", is_district=False),
        ]
        teams = {t["name"]: t for t in rate(games, ALIGNMENT, RULE)["teams"]}
        self.assertTrue(teams["Alpha"]["tie"])
        self.assertTrue(teams["Bravo"]["tie"])

    def test_teams_without_games_are_listed_last_and_unrated(self):
        teams = rate([game("a", "b", 1, 0, is_district=True)], ALIGNMENT, RULE)["teams"]
        self.assertIsNone(teams[-1]["rank"])
        self.assertFalse(teams[-1]["qualifies"])

    def test_qualifies_uses_rule_cut(self):
        games = [game("a", "d", 9, 0, is_district=False), game("b", "d", 1, 0, date="2025-04-02", is_district=False)]
        teams = {t["name"]: t for t in rate(games, ALIGNMENT, RULE)["teams"]}
        self.assertTrue(teams["Alpha"]["qualifies"])
        self.assertFalse(teams["Charlie"]["qualifies"])

    def test_district_champions_are_flagged(self):
        rule = dict(RULE, seed_by="district_champion")
        games = [
            game("a", "b", 7, 0, is_district=True),
            game("c", "d", 7, 0, is_district=True),
        ]
        teams = {t["name"]: t for t in rate(games, ALIGNMENT, rule)["teams"]}
        self.assertTrue(teams["Alpha"].get("district_champion"))
        self.assertTrue(teams["Charlie"].get("district_champion"))
        self.assertFalse(teams["Bravo"].get("district_champion"))

    def test_output_is_deterministic(self):
        games = [game("a", "b", 5, 2, is_district=True), game("c", "d", 1, 0)]
        first = json.dumps(rate(games, ALIGNMENT, RULE), sort_keys=True, default=str)
        second = json.dumps(rate(list(reversed(games)), ALIGNMENT, RULE), sort_keys=True, default=str)
        self.assertEqual(first, second)


class PublishableCheckTest(unittest.TestCase):
    def test_corrupted_breakdown_is_caught(self):
        ratings = rate([game("a", "b", 5, 2, is_district=True)], ALIGNMENT, RULE)
        ratings["teams"][0]["total_points"] += 1
        with self.assertRaises(ValueError) as caught:
            check(ratings)
        self.assertIn("breakdown sums to", str(caught.exception))


class LoaderTest(unittest.TestCase):
    def row(self, **overrides):
        base = {
            "date": "2025-04-01",
            "sport": "baseball",
            "season": "2024-25",
            "level": "varsity",
            "home_school": "Alpha",
            "away_school": "Bravo",
            "home_score": "5",
            "away_score": "2",
            "status": "final",
            "source": "scorebook",
            "source_url": "",
        }
        base.update(overrides)
        return ("inbox.csv", 2, base)

    def test_derives_district_flag(self):
        games = build_games([self.row()], ALIGNMENT, RULE)
        self.assertTrue(games[0]["is_district"])  # Alpha and Bravo share D1

    def test_alias_and_case_insensitive_names(self):
        games = build_games([self.row(home_school="alpha", away_school="charlie")], ALIGNMENT, RULE)
        self.assertEqual(games[0]["home"], "a")
        self.assertFalse(games[0]["is_district"])

    def test_missing_scores_are_named_in_the_error(self):
        with self.assertRaises(ValueError) as caught:
            build_games([self.row(home_score="", away_score="")], ALIGNMENT, RULE)
        self.assertIn("home_score", str(caught.exception))
        self.assertIn("away_score", str(caught.exception))

    def test_unknown_school_is_reported_with_a_fix(self):
        with self.assertRaises(ValueError) as caught:
            build_games([self.row(away_school="Echo")], ALIGNMENT, RULE)
        self.assertIn("unknown school 'Echo'", str(caught.exception))
        self.assertIn("data/alignment/2024-25.json", str(caught.exception))

    def test_all_problems_reported_at_once(self):
        rows = [self.row(status="nonsense"), self.row(home_score="x", date="2025-04-02")]
        with self.assertRaises(ValueError) as caught:
            build_games(rows, ALIGNMENT, RULE)
        self.assertIn("status", str(caught.exception))
        self.assertIn("whole numbers", str(caught.exception))

    def test_ad_export_headers_are_mapped(self):
        # A realistic export: neither our names nor our column order.
        raw = (
            "export.csv",
            2,
            {
                "Game Date": "2025-04-08",
                "Home Team": "Alpha",
                "Visitor": "Charlie",
                "Home Score": "4",
                "Visitor Score": "2",
                "Notes": "",
            },
        )
        game = build_games([raw], ALIGNMENT, RULE)[0]
        self.assertEqual(game["home"], "a")
        self.assertEqual(game["away"], "c")
        self.assertEqual((game["home_score"], game["away_score"]), (4, 2))
        self.assertEqual(game["status"], "final")     # defaulted
        self.assertEqual(game["source"], "import")    # defaulted
        self.assertEqual(game["level"], "varsity")    # defaulted

    def test_five_column_csv_is_enough(self):
        raw = (
            "minimal.csv",
            2,
            {"date": "2025-04-08", "home": "Alpha", "away": "Bravo", "home runs": "3", "away runs": "1"},
        )
        game = build_games([raw], ALIGNMENT, RULE)[0]
        self.assertEqual(game["sport"], "baseball")
        self.assertEqual(game["season"], "2024-25")

    def test_unrecognized_columns_are_ignored(self):
        raw = ("x.csv", 2, {"date": "2025-04-08", "home": "Alpha", "away": "Bravo",
                            "home score": "1", "away score": "0", "Attendance": "42"})
        self.assertEqual(len(build_games([raw], ALIGNMENT, RULE)), 1)

    def test_duplicate_game_rejected(self):
        with self.assertRaises(ValueError) as caught:
            build_games([self.row(), self.row()], ALIGNMENT, RULE)
        self.assertIn("duplicate game", str(caught.exception))

    def test_season_mismatch_rejected(self):
        with self.assertRaises(ValueError) as caught:
            build_games([self.row(season="2025-26")], ALIGNMENT, RULE)
        self.assertIn("does not match the rule season", str(caught.exception))


if __name__ == "__main__":
    unittest.main()

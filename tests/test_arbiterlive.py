"""Arbiter cleaning: one result per game, nothing unplayed, no TBA opponents."""

import unittest

from ingest.adapters.arbiterlive import PLACEHOLDERS, norm, parse_rows

# A row as Arbiter ships it: result letter in one div, score in the next.
ROW = (
    'data-gameid="{id}"><td class="gameRow"> {dow} {mon} {day} <br> 7:30 PM</td>'
    '<td>{home}</td><td><span>{opp}</span></td>'
    '<td><div class="result_{res}">{res}</div>{score}</td>'
)


def row(day, opp, res="W", score="62-47", home="vs", ident=1):
    return ROW.format(
        id=ident, dow="Fri", mon="Dec", day=day, opp=opp, res=res, home=home,
        score=("<div></div><div>%s</div>" % score) if score else "",
    )


class ParseTest(unittest.TestCase):
    def test_only_scored_rows_are_games(self):
        # Gar-Field's real page: a played duplicate, a blank duplicate, and a TBA placeholder.
        html = 'id="gameContent"' + row(11, "Freedom High School")
        html += row(11, "Freedom High School", score=None, ident=2)
        html += row(8, "TBA", score=None, ident=3)
        html += row(19, "Heritage High School", score=None, ident=4)
        games = parse_rows(html, 2026)
        self.assertEqual(len(games), 1)
        self.assertEqual(games[0][2], "Freedom High School")
        self.assertEqual(games[0][3:], (62, 47))

    def test_away_marker_is_read(self):
        away = '<span class="open_400_13px">@<'
        html = 'id="gameContent"' + row(9, "Mountain View High School", home=away, score="56-53")
        self.assertFalse(parse_rows(html, 2026)[0][1])

    def test_placeholders_are_dropped(self):
        for name in ("TBA", "tbd", ""):
            self.assertIn(norm(name), PLACEHOLDERS)
        self.assertNotIn(norm("Colonial Forge High School"), PLACEHOLDERS)


if __name__ == "__main__":
    unittest.main()

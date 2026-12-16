"""An outage must never erase the cached results the nightly build depends on."""

import json
import os
import tempfile
import unittest

from ingest.adapters import arbiterlive, novasportslive


def boom(*args, **kwargs):
    raise PermissionError("HTTP 503 DEPLOYMENT_PAUSED")


class OutageTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.inbox = os.path.join(self.dir, "inbox")
        os.makedirs(os.path.join(self.inbox, "raw"))
        self.csv = os.path.join(self.inbox, "raw", "%s.csv")

    def _keep(self, name, main, argv, module):
        path = self.csv % name
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("date,sport,season,level,home_school,away_school,home_score,away_score,status,source,source_url\n")
            fh.write("2026-12-01,football,2026-27,varsity,a,b,1,0,final,x,http://x\n")
        before = open(path, encoding="utf-8").read()
        original = module.fetch
        module.fetch = boom
        try:
            self.assertEqual(main(argv), 0)
        finally:
            module.fetch = original
        self.assertEqual(open(path, encoding="utf-8").read(), before)

    def test_arbiterlive_outage_keeps_the_csv(self):
        teams = os.path.join(self.dir, "teams.json")
        with open(teams, "w") as fh:
            json.dump({"resolved": [{"school": "a", "entity_id": "1",
                                     "football_varsity_team_id": "2"}]}, fh)
        self._keep("arbiterlive", arbiterlive.main, [
            "--season", "2026-27", "--teams", teams, "--inbox", self.inbox,
            "--alignment", os.path.join(self.dir, "none.json"),
            "--schools-out", os.path.join(self.dir, "schools.json"),
        ], arbiterlive)

    def test_novasportslive_outage_keeps_the_csv(self):
        self._keep("novasportslive", novasportslive.main, [
            "--season", "2026-27", "--inbox", self.inbox, "--limit", "2",
            "--alignment-out", os.path.join(self.dir, "schools.json"),
        ], novasportslive)


if __name__ == "__main__":
    unittest.main()

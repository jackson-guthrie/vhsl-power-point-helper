"""The alignment merge is a trust boundary: only VHSL membership may decide a region."""

import json
import os
import tempfile
import unittest

from ingest.load import attach_coords, load_alignment, mascot_for


class MascotTest(unittest.TestCase):
    """A nickname is dated: a page showing 2026 must not print a name retired in 2021."""

    def test_lookup_uses_the_season_in_force(self):
        entries = [
            {"mascot": "Indians", "from": "2000-01", "to": "2020-21"},
            {"mascot": "Hawks", "from": "2020-21", "to": None},
        ]
        self.assertEqual(mascot_for(entries, "2019-20"), "Indians")
        self.assertEqual(mascot_for(entries, "2020-21"), "Hawks")
        self.assertEqual(mascot_for(entries, "2026-27"), "Hawks")

    def test_unknown_school_has_no_mascot(self):
        self.assertIsNone(mascot_for([], "2026-27"))
        self.assertIsNone(mascot_for(None, "2026-27"))
        self.assertIsNone(mascot_for([{"mascot": "Hawks", "from": "2027-28", "to": None}], "2026-27"))


class CoordinatesTest(unittest.TestCase):
    def test_attach_coords_reads_the_shared_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "coordinates.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump({"schools": {"a": {"lat": 38.6, "lon": -77.3}}}, fh)
            alignment = {"schools": [{"id": "a", "name": "Alpha"}, {"id": "b", "name": "Bravo"}]}
            attach_coords(alignment, path)
            self.assertEqual(alignment["schools"][0]["lat"], 38.6)
            self.assertEqual(alignment["schools"][0]["lon"], -77.3)
            self.assertNotIn("lat", alignment["schools"][1])


def write(directory, name, schools):
    path = os.path.join(directory, name)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"schools": schools}, fh)
    return path


class MembershipTest(unittest.TestCase):
    def test_registry_schools_cannot_join_a_region(self):
        with tempfile.TemporaryDirectory() as tmp:
            official = write(
                tmp,
                "alignment.json",
                [{"id": "a", "name": "Alpha", "region": "6B", "class": 6, "district": "D1"}],
            )
            registry = write(
                tmp,
                "schools.json",
                [
                    {"id": "a", "name": "Alpha", "region": "6B", "class": 6, "district": "D1"},
                    {"id": "b", "name": "Bravo", "region": "6B", "class": 6, "district": "D1"},
                ],
            )
            merged = {school["id"]: school for school in load_alignment([official, registry])["schools"]}

        self.assertEqual(merged["a"]["region"], "6B")
        self.assertIsNone(merged["b"]["region"])
        self.assertIsNone(merged["b"]["district"])

    def test_registry_class_survives_because_points_depend_on_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            official = write(tmp, "alignment.json", [])
            registry = write(
                tmp, "schools.json", [{"id": "c", "name": "Charlie", "class": 5, "region": "5D"}]
            )
            merged = {school["id"]: school for school in load_alignment([official, registry])["schools"]}

        self.assertEqual(merged["c"]["class"], 5)
        self.assertIsNone(merged["c"]["region"])


if __name__ == "__main__":
    unittest.main()

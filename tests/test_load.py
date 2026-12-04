"""The alignment merge is a trust boundary: only VHSL membership may decide a region."""

import json
import os
import tempfile
import unittest

from ingest.load import load_alignment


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

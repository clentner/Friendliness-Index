import json
import unittest
from pathlib import Path

from shapely.geometry import Point, Polygon, box
from pilot.gardens import destination_kind, garden_sites
from pilot.source import allowed_poi

CONFIG = json.loads(Path("poi_config.json").read_text())


class GardenTests(unittest.TestCase):
    def test_selection(self):
        for tags in [{}, {"name": "   "}, {"garden:type": "public"},
                     {"name": "Garden", "access": "private", "foot": "yes"},
                     {"name": "My plot", "allotments": "plot"},
                     *({"name": "Garden", "garden:type": t} for t in
                       ["private", "residential", "flowerbed", "landscaping"])]:
            with self.subTest(tags=tags):
                self.assertFalse(allowed_poi({"leisure": "garden", **tags}, CONFIG))
        for tags in [{"name": "Rose Garden"}, {"garden:type": "botanical"},
                     {"garden:type": "community"}, {"garden:type": "arboretum"}]:
            self.assertTrue(allowed_poi({"leisure": "garden", **tags}, CONFIG))
        self.assertFalse(allowed_poi({"landuse": "allotments"}, CONFIG))
        self.assertEqual(destination_kind({"leisure": "garden", "amenity": "cafe"}, CONFIG), "other")

    def test_fenway_one_parent_five_sections(self):
        parent = {"landuse": "allotments", "name": "Fenway/Richard D. Parker Victory Gardens"}
        child = {"leisure": "garden", "garden:type": "community"}
        self.assertEqual(destination_kind(parent, CONFIG), "garden")
        self.assertEqual(destination_kind(child, CONFIG), "garden")
        sections = {f"w{814025980+i}": box(i, 0, i+1, 1) for i in range(5)}
        self.assertEqual(len(list(garden_sites(sections))), 5)
        sections["w29078392"] = box(0, 0, 5, 1)
        self.assertEqual(list(garden_sites(sections)), [("w29078392", (2.5, 0.5))])

    def test_containment_holes_neighbors_and_duplicates(self):
        area = Polygon(box(0, 0, 5, 5).exterior, [box(2, 2, 4, 4).exterior])
        shapes = {"w1": area, "w2": area, "n1": Point(1, 1), "n2": Point(3, 3),
                  "w3": box(4, 4, 6, 6), "w4": box(6, 5, 7, 6)}
        self.assertEqual([key for key, _ in garden_sites(shapes)], ["n2", "w1", "w3", "w4"])

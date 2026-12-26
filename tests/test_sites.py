"""Admission and grouping rules for facilities with individually mapped parts."""
import json
import unittest
from pathlib import Path

from shapely.geometry import Point, box

from pilot.sites import destination_kind, resolve_sites

CONFIG = json.loads(Path("poi_config.json").read_text())


def classify(**tags):
    return destination_kind(tags, CONFIG)


class SiteTests(unittest.TestCase):
    def test_swimming_requires_evidence_of_access(self):
        for tags in [{"leisure": "swimming_pool"}, {"leisure": "sports_centre", "sport": "swimming"}]:
            for extra in [{}, {"name": "Pool"}, {"access": "customers"}, {"access": "residents", "fee": "yes"},
                          {"access": "private", "foot": "yes"}, {"swimming_pool": "personal", "access": "yes"}]:
                with self.subTest(tags=tags, extra=extra):
                    self.assertIsNone(classify(**tags, **extra))
            for extra in [{"swimming_pool": "public"}, {"access": "yes"}, {"access": "permissive"}, {"operator:type": "public"},
                          {"access": "customers", "fee": "yes"}]:
                self.assertEqual(classify(**tags, **extra), "swimming")
        self.assertEqual(classify(leisure="sports_centre", sport="tennis"), "other")
        self.assertEqual(classify(leisure="sports_centre", sport="swimming",
                                  name="Aquatic Center", opening_hours="Mo-Fr 08:00-20:00"), "swimming")

    def test_independent_destinations_are_not_grouped(self):
        for tags in [{"amenity": "marketplace"}, {"amenity": "fast_food"}, {"shop": "clothes"},
                     {"shop": "storage_rental"}, {"tourism": "attraction", "attraction": "animal"},
                     {"tourism": "attraction", "attraction": "water_slide", "leisure": "swimming_pool"}]:
            self.assertEqual(classify(**tags), "other")

    def test_containment_is_category_specific(self):
        features = {
            "facility": ("swimming", "Aquatic Center", box(0, 0, .001, .001)),
            "pool": ("swimming", "Lap Pool", Point(.0005, .0005)),
            "play": ("playground", "", Point(.0005, .0005)),
        }
        self.assertEqual(set(dict(resolve_sites(features, CONFIG))), {"facility", "play"})

    def test_mini_golf_boundary_with_protruding_green(self):
        features = {
            "course": ("miniature_golf", "", box(0, 0, .001, .001)),
            "green": ("miniature_golf", "", box(.00091, .0002, .00101, .0003)),
            "next": ("miniature_golf", "", box(.00099, .0005, .00109, .0006)),
        }
        self.assertEqual(set(dict(resolve_sites(features, CONFIG))), {"course", "next"})

    def test_fallback_joins_holes_without_a_boundary(self):
        features = {i: ("miniature_golf", "", Point(-75+i%6*.0001, 40+i//6*.0001)) for i in range(18)}
        self.assertEqual(len(list(resolve_sites(features, CONFIG))), 1)

    def test_nearby_playgrounds_and_named_sites(self):
        features = {i: ("playground", name, Point(-75+offset, 40)) for i, (offset, name) in
                    enumerate([(0, "North"), (.0001, ""), (.00025, "South"), (.001, "")])}
        result = dict(resolve_sites(features, CONFIG))
        self.assertEqual(set(result), {0, 2, 3})
        self.assertEqual(result, dict(resolve_sites(dict(reversed(list(features.items()))), CONFIG)))

    def test_groups_cannot_chain_indefinitely(self):
        features = {i: ("playground", "", Point(0, i*.0002)) for i in range(20)}
        self.assertGreater(len(list(resolve_sites(features, CONFIG))), 1)

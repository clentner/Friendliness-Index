import unittest
from unittest.mock import patch

import numpy as np
from shapely.geometry import MultiPolygon, box

from scripts.country_size import count, land_tiles, pyramid, rows
from scripts.road_index import read_index


class CountrySizingTests(unittest.TestCase):
    def test_shared_border_and_existing_overviews(self):
        a = dict(tiles=[0, 1, 2], odds=[100, 100, 50], bytes=1000000)
        b = dict(tiles=[2, 3, 4], odds=[50, 100, 0], bytes=2000000)
        # File 2 has 75% occupancy, and every overview already exists.
        self.assertEqual(count(['a','b'], {'a':a,'b':b}, pyramid([0])), (3,3,4,3))
        self.assertEqual(len(pyramid([0,1])), 5)
        self.assertEqual(len(pyramid([0,512**2-1])), 7)

    def test_mercator_limits_and_antimeridian(self):
        self.assertEqual(rows([90,0,-90]).tolist(), [0,256,511])
        land = land_tiles(MultiPolygon([box(-180,1,-179.9,1.1),box(179.9,1,180,1.1)]))
        self.assertEqual({k//512 for k in land}, {0,511})
        self.assertEqual(len(land), 2)

    def test_rd5_degree_and_cell_axes(self):
        # Longitude index 2, latitude index 1. Just one occupied microcell.
        positions = np.full(1024,4096, dtype='>i4')
        positions[3*32+4:] += 15
        ends = np.full(25,200,dtype='>u8')
        ends[11:] += 4111
        raw = ends.tobytes()+positions.tobytes()+bytes(15+113)
        with patch('scripts.road_index.fetch', return_value=raw):
            sizes = read_index('sample',len(raw))
            self.assertEqual(sizes[35,68],15)
            self.assertEqual(sizes.sum(),15)
            with self.assertRaises(ValueError):
                read_index('sample',len(raw)+1)

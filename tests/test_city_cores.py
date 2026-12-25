import gzip
import math
import tempfile
import unittest
from pathlib import Path

import numpy as np

from scripts.city_cores import HIGH, PACK, WORLD, city_cores, core_shares, high_cells


class CityCores(unittest.TestCase):
    def test_uses_decoded_threshold_and_joins_across_packs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            grid = np.zeros((PACK, PACK), 'u1')
            grid[0, -1] = HIGH
            grid[0, -2] = HIGH - 1
            (root / 'a').write_bytes(gzip.compress(grid.tobytes(), 1))
            grid.fill(0)
            grid[0, 0] = 255
            (root / 'b').write_bytes(gzip.compress(grid.tobytes(), 1))
            xy = high_cells(root, {'9/2/3': 'b', '9/1/3': 'a', '6/0/0': 'ignored'})
        self.assertGreaterEqual(math.expm1((HIGH-1)*math.log(31)/254), 5)
        self.assertLess(math.expm1((HIGH-2)*math.log(31)/254), 5)
        np.testing.assert_array_equal(xy, [[4095, 6144], [4096, 6144]])
        pct, scale, _ = core_shares(xy)
        np.testing.assert_allclose(pct, 200 / (2*np.floor(1000/scale) + 1)**2)

    def test_same_ground_area_at_different_latitudes(self):
        shares = []
        for lat in [27, 47]:
            y = round(WORLD/2 * (1 - math.asinh(math.tan(math.radians(lat)))/math.pi))
            meters = 40075016.69 / WORLD * math.cos(math.radians(lat))
            side = round(1000 / meters)
            xy = np.indices((side, side)).reshape(2, -1).T + [200000, y]
            shares.append(city_cores(xy)[0][2])
        for share in shares:
            self.assertAlmostEqual(share, 25, delta=2)

    def test_scattered_streets_do_not_add_up(self):
        patch = np.indices((16, 16)).reshape(2, -1).T + [200000, 400000]
        compact = np.vstack([patch + [16*(i%2), 16*(i//2)] for i in range(4)])
        scattered = np.vstack([patch + [200*i, 0] for i in range(4)])
        dense, sparse = city_cores(compact), city_cores(scattered)
        self.assertEqual(len(dense), 1)
        self.assertEqual(len(sparse), 4)
        self.assertAlmostEqual(dense[0][2], 4*sparse[0][2], delta=.25)
        self.assertLess(sparse[0][3], sparse[-1][3])
        self.assertEqual(city_cores(patch[:1]), [])
        self.assertEqual(city_cores(np.empty((0, 2))), [])

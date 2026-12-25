import math
import unittest

import numpy as np

from scripts.overview import WORLD, area_mean, neighborhoods, pack, padded, regional, with_detail


class Overview(unittest.TestCase):
    def test_detail_mean_preserves_missing_and_zero(self):
        grid = np.zeros((16, 16), 'u1')
        grid[0, 0] = 255
        grid[0, 8] = 1
        grid[8:, 8:] = 255
        np.testing.assert_array_equal(area_mean(grid, 8), [[5, 1], [0, 255]])

    def test_one_strip_does_not_color_the_metro(self):
        strip = np.ones((64, 64), 'u1')
        strip[32, :] = 255
        dense = np.ones_like(strip)
        dense[28:36, 28:36] = 255
        narrow = list(neighborhoods(padded({(0, 0): strip}, 0, 0), 50000))
        broad = list(neighborhoods(padded({(0, 0): dense}, 0, 0), 50000))
        self.assertTrue(narrow[0].max() > narrow[1].max() > narrow[2].max())
        self.assertGreater(broad[2].max(), 5*int(narrow[2].max()))
        self.assertEqual(pack(strip, *narrow[:2]).size, 64**2 + 32**2 + 16**2)

    def test_constant_ground_area_across_latitudes(self):
        for lat in (27, 47):
            y = round(WORLD/2*(1-math.asinh(math.tan(math.radians(lat)))/math.pi))
            meters = 40075016.69/WORLD*math.cos(math.radians(lat))
            # A single full z9 cell contributes its area divided by 4 km².
            grid = np.zeros((64, 64), 'u1')
            grid[32, 32] = 255
            *_, metro = neighborhoods(padded({(0, 0): grid}, 0, 0), y-32)
            self.assertEqual(metro.max(), 1 + round(254*(meters/2000)**2))

    def test_warm_center_survives_among_equally_walkable_surroundings(self):
        # The same total access in a compact center and a uniform district.
        # Both fit inside one 2 km window. Only one has a hot 500 m core.
        even = np.ones((64, 64), 'u1')
        even[29:35, 29:35] = 111
        hot = even.copy()
        hot[29:35, 29:35] = 71
        hot[30:33, 30:33] = 231
        self.assertEqual(even.sum(), hot.sum())

        def peaks(grid):
            return [int(level.max()) for level in
                    neighborhoods(padded({(0, 0): grid}, 0, 0), 50000)]

        self.assertGreater(peaks(hot)[-1], peaks(even)[-1])
        isolated = np.ones_like(hot)
        isolated[30:33, 30:33] = 231
        self.assertLess(peaks(isolated)[-1], peaks(even)[-1])

    def test_overlapping_windows_cross_pack_edges_and_corners(self):
        grid = np.random.default_rng(12).integers(0, 256, (128, 128), dtype='u1')
        pieces = {(x, y): grid[64*y:64*y+64, 64*x:64*x+64]
                  for x in (0, 1) for y in (0, 1)}
        whole = padded({(0, 0): grid}, 0, 0)
        expected = list(neighborhoods(whole, 48000))
        for x, y in pieces:
            tile = padded(pieces, x, y)
            for actual, level in zip(neighborhoods(tile, 48000+64*y), expected):
                n = len(actual)
                np.testing.assert_array_equal(actual, level[y*n:y*n+n, x*n:x*n+n])

    def test_isolated_block_contributes_only_cool_detail(self):
        area = np.array([[0, 1, 1, 1, 176]], 'u1')
        peaks = np.array([[0, 1, 121, 255, 255]], 'u1')
        np.testing.assert_array_equal(with_detail(area, peaks), [[0, 1, 41, 86, 176]])

    def test_core_respects_local_street_shape_and_pack_edges(self):
        cores = {(0, 0): np.ones((32, 32), 'u1'), (1, 0): np.ones((32, 32), 'u1')}
        cores[0, 0][12, -1] = 192
        peaks = np.ones((32, 32), 'u1')
        peaks[11, 0] = 0
        peaks[12, :2] = 255
        view = regional(cores, peaks, 1, 0)
        # Across the seam, only a cell containing its own high score lights up.
        self.assertEqual(view[12, 0], 192)
        self.assertEqual(view[12, 1], 86)
        self.assertEqual(view[11, 0], 0)
        self.assertEqual(view[13, 0], 1)
        self.assertEqual(np.count_nonzero(view > 1), 2)

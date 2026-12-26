import math
import unittest

import numpy as np

from scripts.overview import (RED_LIMIT, WORLD, area_mean, emphasize_core, neighborhoods, pack, padded,
                              regional, with_detail, write_intermediate)


class Overview(unittest.TestCase):
    def test_cached_write_checks_neighbor_halo_and_skips_unchanged_packs(self):
        levels = [{(x, 0): np.full((n, n), 125, 'u1') for x in range(3)}
                  for n in (64,32,16)]
        cache, out = {}, {}
        write_intermediate(levels, 9, out.__setitem__, cache)
        self.assertEqual(len(out), 3)
        out.clear()
        write_intermediate(levels, 9, out.__setitem__, cache)
        self.assertFalse(out)
        levels[0][0,0][20,-1] = 250
        write_intermediate(levels, 9, out.__setitem__, cache)
        self.assertEqual(set(out), {'6/0/0','6/1/0'})
        full = {}
        write_intermediate(levels, 9, full.__setitem__)
        for key in out:
            np.testing.assert_array_equal(out[key], full[key])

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

    def test_emphasis_fades_along_streets_without_crossing_gaps(self):
        grid = np.zeros((16, 16), 'u1')
        grid[8, :] = 128
        grid[8, 8] = 245
        grid[8, 7] = 10
        for z, steps in [(4, 0), (5, 1), (6, 2), (7, 3), (8, 3), (9, 3), (10, 0)]:
            result = emphasize_core(grid, z)
            self.assertEqual(result.max(), grid.max())
            self.assertEqual(np.count_nonzero(result != grid), steps)
            self.assertTrue(np.all(np.diff(result[8, 8:10+steps].astype(int)) < 0))
            np.testing.assert_array_equal(result[:, :9], grid[:, :9])

    def test_no_emphasis_from_separate_cool_streets(self):
        grid = np.random.default_rng(5).integers(0, 90, (32, 32), dtype='u1')
        for z in range(5, 10):
            np.testing.assert_array_equal(emphasize_core(grid, z), grid)

    def test_compact_center_grows_without_spreading_the_hottest_band(self):
        grid = np.full((24, 24), 100, 'u1')
        grid[12, 11:13] = [234, 255]
        for z in range(5, 10):
            out = emphasize_core(grid, z)
            self.assertGreater(out[12, 13], grid[12, 13])
            np.testing.assert_array_equal(out > RED_LIMIT, grid > RED_LIMIT)
            np.testing.assert_array_equal(out[grid > RED_LIMIT], [234, 255])

    def test_emphasis_tapers_as_warm_streets_fill_the_view(self):
        results = []
        for radius in (0, 2, 3):
            grid = np.full((24, 24), 128, 'u1')
            grid[12-radius:13+radius, 12-radius:13+radius] = 225
            grid[12, 13] = 128
            results.append(emphasize_core(grid, 9)[12, 13])
        self.assertGreater(results[0], results[1])
        self.assertGreater(results[1], results[2])
        self.assertEqual(results[2], 128)

    def test_emphasis_matches_across_pack_corners_and_does_not_feed_coarser_levels(self):
        levels = []
        expected = []
        for z, n in [(6, 32), (5, 16), (4, 8)]:
            grid = np.full((2*n, 2*n), 100, 'u1')
            grid[n-1, n-1] = 240
            # The upper-left pack also supplies part of the density window.
            grid[n-4:n-1, n-4:n] = 225
            levels.append({(x, y): grid[n*y:n*y+n, n*x:n*x+n]
                           for x in range(2) for y in range(2)})
            expected.append(emphasize_core(grid, z)[n:, n:])
        result = {}
        write_intermediate(levels, 6, result.__setitem__)
        np.testing.assert_array_equal(result['3/1/1'], pack(*expected))
        self.assertGreater(result['3/1/1'][0], 100)
        self.assertTrue(np.all(result['3/1/1'][-64:] == 100))

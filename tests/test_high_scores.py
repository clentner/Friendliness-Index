"""Regression checks for the sparse scores attached to a detail pack."""
import tempfile
import unittest
from pathlib import Path

import numpy as np


@unittest.skipUnless(Path('data/states.zip').exists(), 'install national boundaries first')
class HighScores(unittest.TestCase):
    def test_overflow_round_trip_preserves_overview_input(self):
        from scripts import national as n
        grid = np.zeros((2048, 2048), dtype='u1')
        grid[0,:4] = n.encode(np.array([1, 29.9, 50, 106.25]))
        peaks = np.array([(1,29.9),(2,50),(3,106.25)], dtype=n.PEAK)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'tile.gz'
            n.save(path,grid)
            self.assertEqual(n.read_detail(path)[1].size, 0)
            n.save(path,grid,peaks)
            np.testing.assert_array_equal(n.unpack(path),grid)
            np.testing.assert_array_equal(n.read_detail(path)[1],peaks)
            peaks['index'][0] = 0
            n.save(path,grid,peaks)
            with self.assertRaises(ValueError):
                n.read_detail(path)

    def test_overlapping_states_keep_highest_real_score(self):
        from scripts import national as n
        a = np.array([(30,51),(3,119)], dtype=n.PEAK)
        b = np.array([(3,100),(4,50),(30,83)], dtype=n.PEAK)
        expected = np.array([(3,119),(4,50),(30,83)], dtype=n.PEAK)
        for x,y in ((a,b),(b,a)):
            np.testing.assert_array_equal(n.merge_peaks(x,y),expected)

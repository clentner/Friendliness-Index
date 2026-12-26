from pathlib import Path
import unittest

import numpy as np


@unittest.skipUnless(Path('data/states.zip').exists(), 'install national boundaries first')
class CapStudy(unittest.TestCase):
    def test_summary_counts_strict_overflow_and_uses_only_upper_tail(self):
        from scripts.cap_study import summarize
        grid = np.array([np.nan, 0, 30, 50, 75, 100, 150, 151])
        stats = summarize(grid)
        self.assertEqual(stats['mapped'], 7)
        self.assertEqual([stats[f'above{n}'] for n in (30,50,75,100,150)], [5,4,3,2,1])
        self.assertAlmostEqual(stats['p90'], 150.6)
        self.assertIsNone(summarize(grid[:3])['p99'])
        with self.assertRaises(ValueError):
            summarize(grid[:1])

    @unittest.skipUnless(Path('build/routes.dll').exists(), 'build native scorer first')
    def test_uncapped_scores_use_destinations_outside_the_crop(self):
        from scripts.cap_study import score_window
        # Walk 20 m along a road to a cluster of destinations past the edge.
        edges = np.array([[1, -.5, .5, 2, .5, .5]])
        places = np.tile([-.5, .5], (140, 1))
        grid = score_window(edges, places, np.array([0, 0]), 4, 20)
        self.assertAlmostEqual(float(grid[0,0]), 140*np.exp(-20/120), places=4)
        self.assertTrue(np.isnan(grid[-1,-1]))

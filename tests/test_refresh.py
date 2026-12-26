import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np


@unittest.skipUnless(Path('data/states.zip').exists(), 'install national boundaries first')
class Refresh(unittest.TestCase):
    def test_state_replacement_can_reduce_scores_and_preserves_neighbors(self):
        from scripts import national as n, refresh as r
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for state in ('old/MA', 'old/RI', 'new/MA', 'site/datasets'):
                (root/state).mkdir(parents=True)
            grid = np.zeros((2048,2048), dtype='u1')
            grid[0,:3] = [250, 120, 0]
            n.save(root/'old/MA/513.gz', grid)
            n.save(root/'old/MA/514.gz', grid)
            grid[0,:3] = [0, 150, 180]
            n.save(root/'old/RI/513.gz', grid)
            grid[0,:3] = [90, 255, 0]
            n.save(root/'new/MA/513.gz', grid, np.array([(1,52)], dtype=n.PEAK))
            index = {'9/1/1':'stale', '9/1/2':'removed', '9/2/1':'unaffected'}
            with patch.object(n, 'DATA', root/'new'), patch.object(n, 'SITE', root/'site'):
                r.replace_grids(index, root/'old', ['MA'], ['MA'])
            self.assertNotIn('9/1/2', index)
            self.assertEqual(index['9/2/1'], 'unaffected')
            grid, peaks = n.read_detail(root/'site/datasets'/index['9/1/1'])
            np.testing.assert_array_equal(grid[0,:3], [90,255,180])
            self.assertEqual(peaks['score'].tolist(), [52])

    def test_resume_after_publish_verifies_without_redeploying(self):
        from scripts import refresh as r
        current = {'refreshed':['MA'], 'packs':{}}
        with tempfile.TemporaryDirectory() as temp, patch.object(r, 'ROOT', Path(temp)), \
             patch.object(r, 'remote', return_value=current), patch.object(r.n, 'verify') as verify, \
             patch.object(r.subprocess, 'run') as deploy, patch.object(r.time, 'sleep'):
            r.publish('MA', {}, current)
            deploy.assert_not_called()
            verify.assert_called_once_with(r.LIVE, 'MA')
            self.assertEqual(r.read(Path(temp)/'MA.json')['manifest'], current)

    def test_previous_manifest_can_briefly_reappear_during_propagation(self):
        from scripts import refresh as r
        with patch.object(r, 'remote', side_effect=[1,2,1,2,2]) as fetch, patch.object(r.time, 'sleep'):
            r.wait_for_release(1,2)
            self.assertEqual(fetch.call_count, 5)

    def test_foreign_deployment_stops_queue_without_receipt(self):
        from scripts import refresh as r
        with tempfile.TemporaryDirectory() as temp, patch.object(r, 'ROOT', Path(temp)), \
             patch.object(r, 'remote', return_value={'other':True}), patch.object(r.subprocess, 'run') as deploy:
            with self.assertRaises(RuntimeError):
                r.publish('MA', {}, {'refreshed':['MA']})
            deploy.assert_not_called()
            self.assertFalse((Path(temp)/'MA.json').exists())

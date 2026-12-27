"""International release invariants, including state/country code collisions."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np


@unittest.skipUnless(Path('data/states.zip').exists(), 'requires national boundary inputs')
class Countries(unittest.TestCase):
    def test_scope(self):
        from scripts.country_size import TARGET
        from scripts.country_score import GROUPS, UNITS
        from scripts.country_sources import SOURCES
        from scripts.international import CENTERS
        self.assertEqual(set(CENTERS),set(TARGET)|{'TR','PR'})
        self.assertCountEqual([c for k in GROUPS for c in UNITS.get(k,(k,))],CENTERS.keys())
        self.assertCountEqual([c for v in GROUPS.values() for c in v],SOURCES.keys())

    def test_puerto_rico_shoreline(self):
        import shapely
        from scripts import country_score
        from scripts.international import CENTERS
        # The Census geometry must stand on its own without a global download.
        with patch.object(country_score,'boundary_source'), patch.object(country_score,'boundaries',return_value=[]):
            pr = country_score.regions.__wrapped__()['PR'][1]
        for lon,lat in CENTERS['PR']:
            self.assertTrue(shapely.contains_xy(pr,lon,lat), (lon,lat))

    def test_shared_pack_retains_prior_values_and_peak(self):
        from scripts import international as app
        n = app.n
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'CA').mkdir()
            (root/'datasets').mkdir()
            index={}
            with patch.object(app,'SITE',root),patch.object(app,'DATA',root),patch.object(n,'SITE',root):
                old=np.zeros((2048,2048),'u1')
                old[0,:3]=[255,111,0]
                n.publish_pack(index,'9/2/3',old,np.array([(0,55.)],n.PEAK))
                new=np.zeros_like(old)
                new[0,:3]=[255,0,255]
                n.save(root/'CA'/'1027.gz',new,np.array([(0,44.),(2,36.)],n.PEAK))
                app.merge(index,'CA')
                grid,high=n.read_detail(root/'datasets'/index['9/2/3'])
                self.assertEqual(grid[0,:3].tolist(),[255,111,255])
                self.assertEqual(high.tolist(),[(0,55.),(2,36.)])

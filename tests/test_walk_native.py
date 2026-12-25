"""Run after compiling scripts/walk.c. Test physical proximity without connectivity."""
import unittest
from pathlib import Path
import numpy as np
from pilot.metric import Graph, score

@unittest.skipUnless(Path('build/routes.dll').exists(),'build native scorer first')
class Walking(unittest.TestCase):
    def test_divided_highway(self):
        from scripts.national import search
        # Parallel sidewalks 30 m apart. A footbridge may join their far ends.
        for length,bridge,expected in [(100,False,0),(100,True,np.exp(-230/120)),(400,True,0)]:
            nodes=np.array([[0.,0.],[length,0.],[0.,30.],[length,30.]])
            pairs=np.array([[0,1],[2,3]]+([[1,3]] if bridge else []))
            lengths=np.array([length,length]+([30] if bridge else []))
            actual=search(4,pairs,lengths,[2],[0],[0],[0])
            np.testing.assert_allclose(actual,[expected])
            original,_=score(Graph(nodes,pairs,lengths),nodes[:1],nodes[2:3])
            np.testing.assert_allclose(actual,original)

    def test_multiple_routes_and_connectors(self):
        from scripts.national import search
        actual=search(3,[[0,1],[0,2],[1,2]],[100,400,100],[0,0],[5,20],[2,2],[10,590])
        np.testing.assert_allclose(actual,[np.exp(-215/120)+np.exp(-230/120),np.exp(-795/120)])



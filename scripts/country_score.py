"""Build one country in its own directory, separate from US state codes."""
from functools import lru_cache
from pathlib import Path
import sys

import shapefile
import shapely
from shapely.geometry import shape

from scripts import national as n
from scripts.country_size import boundaries, download as boundary_source
from scripts.country_sources import DATA, SOURCES, DATE

ROOT = Path('build/world')
UNITS = {'IT': ('IT', 'SM', 'VA')}
GROUPS = {code: (('ES', 'IC') if code == 'ES' else (code,))
          for code in SOURCES if code != 'IC'}


def source_path(code):
    return DATA/(SOURCES[code].split('/')[-1]+'-'+DATE+'.osm.pbf')


@lru_cache(maxsize=1)
def regions():
    cache = Path('build/sizing')
    cache.mkdir(exist_ok=True, parents=True)
    areas = {code: (name, geom) for code,name,geom in boundaries(boundary_source(cache,'units'))
             if code in SOURCES or code in ('VA','SM')}
    # The generalized shoreline clips Old San Juan and Culebra. Use the
    # same Census source as the states without changing the US rollout.
    with shapefile.Reader('data/states.zip') as reader:
        pr = next(r for r in reader.iterShapeRecords() if r.record.STUSPS == 'PR')
        areas['PR'] = (pr.record.NAME, shape(pr.shape.__geo_interface__))
    return areas


def region(code):
    names = UNITS.get(code, (code,))
    return shapely.union_all([regions()[key][1] for key in names])


def score(code, workers):
    part = 'ES' if code == 'IC' else code
    geometry = region(part)
    if part == 'ES':
        canaries = shapely.box(-19, 26, -12, 30)
        geometry = geometry.intersection(canaries) if code=='IC' else geometry.difference(canaries)
    n.DATA = DATA
    n.STATES[code] = (regions()[part][0], geometry)
    src = source_path(code)
    if not src.is_file():
        raise FileNotFoundError(src)
    n.extract(code, src, halo=224 if code=='CA' else 55)
    n.score_state(code,workers)


if __name__=='__main__':
    score(sys.argv[1],int(sys.argv[2]))

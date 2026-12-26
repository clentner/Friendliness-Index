"""Generate an unsaturated walking-score fixture inside each published state."""
import sys
from pathlib import Path
from scripts.national import DATA, SITE, STATES, unpack, geographic, json, np, shapely

site = Path(sys.argv[1]) if len(sys.argv)>1 else SITE
manifest = json.loads((site/'manifest.json').read_text())
fixtures = {}
for code in manifest['states']:
    for path in sorted((DATA/code).glob('*.gz'), key=lambda p:p.stat().st_size, reverse=True):
        grid = unpack(path)
        y,x = np.where((grid>75)&(grid<245))
        if not len(x): continue
        i,j = divmod(int(path.stem),512)
        lon,lat = geographic(i*2048+x+.5,j*2048+y+.5)
        geom = STATES[code][1]
        shapely.prepare(geom)
        inside = np.flatnonzero(shapely.contains_xy(geom,lon,lat))
        if not len(inside): continue
        k = inside[len(inside)//2]
        raw = grid[y[k],x[k]]
        fixtures[code] = [float(lon[k]),float(lat[k]),float(np.expm1((int(raw)-1)*np.log(31)/254))]
        break
assert fixtures.keys()==manifest['states'].keys()
print(json.dumps(fixtures))

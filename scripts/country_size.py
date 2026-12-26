"""Estimate national score packs without reading PBFs or running the scorer."""
import argparse
import csv
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re
import subprocess
from scripts.road_index import collect
from scipy.optimize import nnls

import numpy as np
import shapefile
import shapely
from shapely.geometry import shape

SOURCES = {
    'units': ('https://naciscdn.org/naturalearth/10m/cultural/ne_10m_admin_0_map_units.zip',
              '45bebe2aaf8bf42b9daf4428594925bcb11eabd32fe9dc6e0acf681438053eb5'),
}
WEST = 'AT BE CH DE FR LI LU MC NL'.split()
BROAD = WEST + 'AD ES GB IE IT PT SM VA'.split()
TARGET = 'CA MX CY JP'.split() + BROAD
# Map units let us keep overseas territories separate. Use UM for the
# outlying US islands and group the entire island of Cyprus for planning.
ISLAND = {'CYN', 'CNM', 'ESB', 'WSB'}
NAMES = dict(GB='United Kingdom', US='United States', UM='US Minor Outlying Islands',
             CY='Cyprus (whole island)', PS='Palestine', NL='Netherlands',
             BA='Bosnia and Herzegovina', BE='Belgium', SO='Somalia', GE='Georgia',
             RS='Serbia', IQ='Iraq', PT='Portugal', TZ='Tanzania', FR='France',
             PG='Papua New Guinea', AG='Antigua and Barbuda', NO='Norway',
             KZ='Kazakhstan', BR='Brazil', AU='Australia')


def download(folder, name):
    url, expected = SOURCES[name]
    path = folder / (name + '.zip')
    if not path.exists():
        subprocess.run(['curl', '-fLsS', '--retry', '3', '-o', str(path), url], check=True)
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError(f'Unexpected source version at {path}. Check before updating the digest.')
    return path


def boundaries(path):
    units = defaultdict(list)
    names = {}
    with shapefile.Reader(str(path)) as reader:
        for unit in reader.iterShapeRecords():
            rec = unit.record
            code = rec.ISO_A2_EH
            if rec.ADM0_A3 == 'UMI':
                code = 'UM'
            if rec.GU_A3 in ISLAND:
                code = 'CY'
            if code == '-99':
                code = rec.GU_A3
            names[code] = NAMES.get(code, rec.GEOUNIT)
            units[code].append(shape(unit.shape.__geo_interface__))
    for code, parts in units.items():
        yield code, names[code], shapely.union_all([shapely.make_valid(p) for p in parts])


def latitudes(y):
    return np.degrees(np.arctan(np.sinh(np.pi * (1 - y / 256))))


def land_tiles(geometry):
    """Exact intersections in lon/lat. Query components separately across 180°."""
    cells = set()
    for part in shapely.get_parts(geometry):
        west, south, east, north = part.bounds
        if north < -85.05112878 or south > 85.05112878:
            continue
        x0, x1 = np.clip(np.floor((np.array([west, east])+180)*512/360), 0, 511).astype(int)
        y0, y1 = rows([north, south])
        y, x = np.mgrid[y0:y1+1, x0:x1+1].reshape(2, -1)
        boxes = shapely.box(x*360/512-180, latitudes(y+1), (x+1)*360/512-180, latitudes(y))
        shapely.prepare(part)
        cells.update((512*x+y)[shapely.intersects(part, boxes)].tolist())
    return cells


def rows(lat):
    lat = np.clip(lat, -85.05112878, 85.05112878)
    return np.clip(np.floor((1-np.arcsinh(np.tan(np.radians(lat)))/np.pi)*256), 0, 511).astype(int)



def road_points(paths):
    # Sort microcells by pack for fast lookups even in multipolygon countries.
    data = []
    for path in paths:
        x, y = path.name.split('.')[0].split('_')
        west = int(x[1:])*(1 if x[0]=='E' else -1)
        south = int(y[1:])*(1 if y[0]=='N' else -1)
        with np.load(path) as archive:
            a = archive['counts']
        j, i = np.nonzero(a)
        data.append(np.column_stack((i+west*32, j+south*32, a[j,i])).astype('i'))
    cells = np.concatenate(data)
    del data
    tile = ((cells[:,0]+180*32)*512//(360*32))*512 + rows((cells[:,1]+.5)/32)
    offsets = np.cumsum(np.bincount(tile, minlength=512**2))
    return cells[tile.argsort(kind='stable')], np.r_[0, offsets]


def profile(geometry, land, points):
    cells, offsets = points
    occupied = [cells[offsets[k]:offsets[k+1]] for k in land if offsets[k]<offsets[k+1]]
    if not occupied:
        return np.empty(0, int), np.empty((0,3))
    x, y, size = np.concatenate(occupied).T
    lon, lat = (x+.5)/32, (y+.5)/32
    shapely.prepare(geometry)
    inside = shapely.contains_xy(geometry, lon, lat)
    if inside.any():
        kb = size[inside].astype(float)/1000
        lat, lon = lat[inside], lon[inside]
    else:
        # A tiny area such as Vatican City may have no cell center at all.
        # Apportion the signal of overlapping cells by its share of their area.
        boxes = shapely.box(x/32, y/32, (x+1)/32, (y+1)/32)
        overlap = shapely.intersection(geometry, boxes)
        share = shapely.area(overlap)*32**2
        valid = share > 0
        kb = size[valid]*share[valid]/1000
        lon, lat = shapely.get_coordinates(shapely.point_on_surface(overlap[valid])).T
    tile = np.floor((lon+180)*512/360).astype(int)*512 + rows(lat)
    keys, inverse = np.unique(tile, return_inverse=True)
    sec = 1/np.cos(np.radians(lat))
    return keys, np.array([np.bincount(inverse, weights=w) for w in
                           (kb, kb*sec, np.sqrt(kb)*sec)]).T


def pyramid(detail):
    """Use the same 8x8 grouping at each of the three overview stages."""
    return {f'{z}/{(k//512) >> (9-z)}/{(k%512) >> (9-z)}'
            for k in detail for z in (9, 6, 3, 0)}


def baseline(site):
    manifest = json.loads((site/'manifest.json').read_text())
    if manifest.get('aggregation') != 'area-v1':
        raise ValueError('Expected the area-v1 national release')
    current = {}
    for key, name in manifest['packs'].items():
        z, x, y = map(int, key.split('/'))
        if z == 9:
            current[x*512+y] = (site/'datasets'/name).stat().st_size
    if pyramid(current) != set(manifest['packs']):
        raise ValueError('Unexpected overview layout')
    sizes = [(site/'datasets'/name).stat().st_size for name in manifest['packs'].values()]
    return current, sum(sizes)/sum(current.values())

# kB of routing payload in one z9 pack. Sparser bins include many
# non-pedestrian routes. The densest bins almost always produce a file.
BINS = [1, 2, 3, 5, 10, 20, 50, 100]


def fit(features, actual):
    # Approximate the compressed blank plane, then fit two nonnegative terms
    # for route volume and geographic spread at Mercator's local scale.
    coeff = nnls(features[:,1:], np.maximum(0, actual-4100))[0]
    raw = 4100 + features[:,1:] @ coeff
    bins = np.digitize(features[:,0], BINS)
    probability = []
    correction = []
    for i in range(len(BINS)+1):
        group = bins == i
        if not group.any():
            raise ValueError('Need a full national reference build to calibrate')
        probability.append(round(100*np.mean(actual[group]>0)))
        correction.append(actual[group].sum()/raw[group].sum())
    return coeff, np.array(probability), np.array(correction)


def estimate(model, features):
    coeff, probability, correction = model
    bins = np.digitize(features[:,0], BINS)
    return probability[bins], (4100 + features[:,1:] @ coeff)*correction[bins]


def validate(features, keys, current):
    actual = np.array([current.get(k,0) for k in keys])
    print('US detail packs: proxy hits',np.count_nonzero(actual),'of',len(current),
          'with',len(keys),'candidates')
    # Hold out geographic groups of 8x8 packs, including portions of Alaska.
    predicted = np.zeros((2,len(keys)))
    folds = (keys//4096 + (keys%512)//8) % 5
    for fold in range(5):
        test = folds == fold
        model = fit(features[~test], actual[~test])
        predicted[:,test] = estimate(model, features[test])
    for name, mask in [('US',keys>=0), ('Alaska',latitudes(keys%512)>51)]:
        reference = [v for k,v in current.items() if name=='US' or latitudes(k%512)>51]
        print(name,'held out: predicted / actual',round(predicted[0,mask].sum()/100),
              len(reference),'files,',round(predicted[1,mask].sum()/1e6,2),
              round(sum(reference)/1e6,2),'MB')
    return fit(features, actual)


def count(selected, countries, live):
    # Combine probabilities of at least one nonempty child. A shared
    # overview is replaced in place, so contributes zero additional files.
    empty, full = {}, set()
    for code in selected:
        item = countries[code]
        for tile, odds in zip(item['tiles'],item['odds']):
            for key in pyramid([tile]) - live:
                full.add(key)
                if odds:
                    empty[key] = empty.get(key,1)*(1-odds/100)
    mb = sum(countries[k]['bytes'] or 0 for k in selected)/1e6
    return int(sum(1-v for v in empty.values())+.5), len(empty), len(full), round(mb,3)


def report(site, cache, output):
    current, overhead = baseline(site)
    live = pyramid(current)
    points = road_points(collect(cache/'router'))
    units = list(boundaries(download(cache,'units')))
    units.sort(key=lambda row: (row[0]!='US', row[1]))
    countries = {}
    for code, name, geometry in units:
        land = land_tiles(geometry)
        keys, features = profile(geometry, land, points)
        if code=='US':
            model = validate(features, keys, current)
            continue
        odds, sizes = estimate(model,features)
        values = dict(zip(keys,odds.tolist()))
        tiles = sorted(land | set(values))
        countries[code] = dict(name=name, tiles=tiles, odds=[values.get(k,0) for k in tiles],
                               bytes=round(sum(sizes)*overhead) if len(keys) else None)
    output.mkdir(parents=True,exist_ok=True)
    page, table = output/'index.html', output/'countries.csv'
    total = sum(p.is_file() for p in site.rglob('*'))
    total += sum(not p.exists() for p in (page,table) if p.resolve().is_relative_to(site.resolve()))
    presets = {'Requested regions':TARGET, 'Western Europe':BROAD, 'Core nine':WEST,
               'Canada + Mexico':['CA','MX'], 'Japan + Cyprus':['JP','CY'],
               'World':list(countries)}
    with table.open('w',newline='',encoding='utf-8-sig') as out:
        writer = csv.writer(out)
        writer.writerow(['code','area','net_files_est','net_files_all_routes','net_files_land',
                         'score_MB_est','no_signal_codes','members'])
        for label, codes in presets.items():
            stats = count(codes,countries,live)
            print(label,stats)
            writer.writerow(['',label,*stats,' '.join(k for k in codes if not countries[k]['bytes']),' '.join(codes)])
        for code, item in countries.items():
            stats = count([code],countries,live)
            if code in TARGET:
                print(code,stats)
            writer.writerow([code,item['name'],*(stats[:4] if item['bytes'] else ('','',stats[2],'')),
                             '' if item['bytes'] else code,code])
        writer.writerow(['US','United States (live)',0,0,0,0,'','US'])
    data = dict(areas=countries, baseline=sorted(current), inputs=total, presets=presets,
                snapshot=re.search(r'\d{2}-[A-Z][a-z]+-\d{4}', (cache/'router/segments.html').read_text())[0])
    template = Path(__file__).with_name('country-planner.html').read_text(encoding='utf8')
    page.write_text(template.replace('__DATA__',json.dumps(data,separators=(',',':')).replace('<',r'\u003c')),
                    encoding='utf8')
    print('Site inputs',total,'of 17999. Report:',page)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--site',type=Path,default=Path('build/refresh/site'))
    parser.add_argument('--cache',type=Path,default=Path('build/sizing'))
    parser.add_argument('--output',type=Path,default=Path('build/sizing/report'))
    args = parser.parse_args()
    report(args.site,args.cache,args.output)

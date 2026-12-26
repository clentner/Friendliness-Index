"""Rescore small downtown windows with the national metric before byte encoding."""
import argparse
import base64
import csv
import ctypes
import gzip
import importlib.util
import json
import math
from pathlib import Path
import subprocess
import time

import numpy as np
import osmium
from scipy.spatial import cKDTree
from shapely import contains_xy

from pilot.source import permitted, walking
from scripts import national as nat


# City, longitude, latitude. New Jersey supplies its part of the two river views.
CITIES = {
    'NY': ('New York', -73.975, 40.738),
    'IL': ('Chicago', -87.632, 41.885),
    'CA': ('San Francisco', -122.408, 37.785),
    'MA': ('Boston', -71.065, 42.35),
    'WA': ('Seattle', -122.332, 47.613),
    'PA': ('Philadelphia', -75.1636, 39.9526),
}
OUT = Path('build/caps')


def window(code):
    _, lon, lat = CITIES[code]
    scale = 40075016.69 / nat.WORLD * math.cos(math.radians(lat))
    side = round(10000 / scale)
    origin = np.rint(np.array(nat.project(lon, lat)) - side/2).astype(int)
    return origin, side, scale


def policy_files(path):
    spec = importlib.util.spec_from_file_location('sites', path/'pilot/sites.py')
    sites = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sites)
    return sites, json.loads((path/'poi_config.json').read_text())


def road_cache(data, state, source):
    root = data/state
    stamp = root/'done'
    return (stamp.exists() and Path(stamp.read_text()).name == source.name
            and any(root.glob('*.edges')))


def extract(args, state):
    sites, config = policy_files(args.policy)
    name = nat.STATES[state][0].lower().replace(' ', '-') + '-261224.osm.pbf'
    source = args.data/name if (args.data/name).exists() else OUT/name
    roads = not road_cache(args.data, state, source)
    cities = ['NY','PA'] if state == 'NJ' else [state]
    bounds = []
    for city in cities:
        origin, side, scale = window(city)
        margin = 3000/scale
        west, north = nat.geographic(*(origin-margin))
        east, south = nat.geographic(*(origin+side+margin))
        bounds.append((west, south, east, north))

    def inside(x, y):
        return any(w <= x <= e and s <= y <= n for w,s,e,n in bounds)

    print(state, source, 'extract roads' if roads else 'reuse roads', flush=True)
    features, places, edges = {}, [], []
    stream = osmium.FileProcessor(str(source), osmium.osm.NODE | osmium.osm.WAY)
    keys = list(config['allow'])
    if roads:
        keys.append('highway')
    stream.with_locations('sparse_file_array').with_filter(osmium.filter.KeyFilter(*keys))
    for obj in stream:
        if obj.is_node():
            x, y = obj.location.lon, obj.location.lat
            if not inside(x,y):
                continue
            pts = [(obj.id,x,y)]
        else:
            if not obj.nodes:
                continue
            pts = [(p.ref,p.lon,p.lat) for p in obj.nodes if p.location.valid()]
            if len(pts) != len(obj.nodes) or not any(inside(x,y) for _,x,y in pts):
                continue
        tags = dict(obj.tags)
        if roads and obj.is_way() and walking(tags) and tags.get('highway') not in ('motorway','motorway_link'):
            edges.extend(a+b for a,b in zip(pts,pts[1:]) if a[0]!=b[0])
        kind = sites.destination_kind(tags,config) if permitted(tags) else None
        if not kind:
            continue
        coords = [(x,y) for _,x,y in pts]
        if kind == 'other':
            if len(pts)>1 and pts[0]==pts[-1]:
                coords.pop()
            places.append(tuple(sum(axis)/len(coords) for axis in zip(*coords)))
        else:
            features[obj.type_str()+str(obj.id)] = (kind, tags.get('name',''), sites.site_geometry(coords))
    places.extend(xy for _,xy in sites.resolve_sites(features,config))
    places = np.column_stack(nat.project(*np.asarray(places).T))
    if roads:
        edges = np.asarray(edges,dtype='d')
        for i in (1,4):
            edges[:,i],edges[:,i+1] = nat.project(edges[:,i],edges[:,i+1])
    np.savez(OUT/f'{state}-source.npz', places=places, edges=edges)
    print(state, len(places), 'destinations', len(edges), 'new segments', flush=True)


def score_window(edges, places, origin, side, scale):
    """Same subdivisions, snapping, connectors and routing as national.compute."""
    low, high = origin-55, origin+side+55
    keep = np.ones(len(edges), bool)
    for i in (0,1):
        a, b = edges[:,1+i], edges[:,4+i]
        keep &= (np.minimum(a,b) <= high[i]) & (np.maximum(a,b) >= low[i])
    xy, pairs, length = nat.graph(edges[keep], scale)
    xy = np.ascontiguousarray(xy-origin, 'd')
    places = places[np.all((places >= low) & (places <= high), axis=1)]
    pd, pn = cKDTree(xy).query(places-origin, distance_upper_bound=35/scale)
    good = np.isfinite(pd)
    dist = np.full((side,side), np.inf)
    nodes = np.empty(dist.shape, 'i')
    ptr = ctypes.c_void_p
    lib = ctypes.CDLL(str(Path('build/routes.dll').resolve()))
    lib.nearest(len(xy), ptr(xy.ctypes.data), ctypes.c_double(scale), side,
                ptr(nodes.ctypes.data), ptr(dist.ctypes.data))
    mask = np.isfinite(dist)
    scores = np.full(dist.shape, np.nan, 'f4')
    scores[mask] = nat.search(len(xy), pairs, length, pn[good], pd[good]*scale,
                              nodes[mask], np.sqrt(dist[mask])*scale)
    return scores


def score(data, code):
    origin, side, _ = window(code)
    r, c = np.indices((side, side))
    x, y = c+origin[0], r+origin[1]
    lon, lat = nat.geographic(x+.5, y+.5)
    out = np.full(x.shape, np.nan, '<f4')
    for state in ([code,'NJ'] if code in ('NY','PA') else [code]):
        inside = contains_xy(nat.STATES[state][1], lon, lat)
        with np.load(OUT/f'{state}-source.npz') as source:
            places, roads = source['places'], source['edges']
        for key in np.unique(((x//2048)*512 + y//2048)[inside]):
            tx, ty = divmod(int(key), 512)
            mask = inside & (x//2048 == tx) & (y//2048 == ty)
            scale = 40075016.69/nat.WORLD * math.cos(math.radians(
                nat.geographic(tx*2048+1024,ty*2048+1024)[1]))
            if len(roads):
                edges = roads
            else:
                path = data/state/f'{key}.edges'
                edges = np.memmap(path, mode='r', dtype='d').reshape(-1,6)
            values = score_window(edges, places, origin, side, scale)
            out[mask] = np.fmax(out[mask], values[mask])
    return out


CAPS = (30, 50, 75, 100, 150)


def summarize(grid):
    finite = grid[np.isfinite(grid)]
    high = finite[finite > 30]
    if not len(finite):
        raise ValueError('No scored samples')
    return {
        'mapped': len(finite),
        **{f'above{cap}': int(np.count_nonzero(high > cap)) for cap in CAPS},
        **{f'p{q}': float(np.percentile(high,q)) if len(high) else None for q in (90,95,99)},
        'peak': float(finite.max()),
    }


def report():
    # Use the actual block palette from the map, including its alpha.
    js = """const src = require('fs').readFileSync('web/national/tiles.js','utf8');
    const colors = require('vm').runInNewContext(src+'\\nnew Uint8Array(palettes[12].buffer)');
    console.log(JSON.stringify(Array.from(colors)))"""
    palette = json.loads(subprocess.check_output(['node','-e',js]))
    rows, cities, scores = [], {}, []
    for code, (name, lon, lat) in CITIES.items():
        origin, side, scale = window(code)
        grid = np.fromfile(OUT/f'{code}.f32','<f4').reshape(side,side)
        if np.isinf(grid).any() or (grid < 0).any():
            raise ValueError(f'Invalid score in {name}')
        scores.append(grid.ravel())
        stats = summarize(grid)
        rows.append(dict(city=name, **stats))
        cities[code] = dict(name=name, side=side, origin=origin.tolist(), scale=scale, **stats,
                            data=base64.b64encode(gzip.compress(grid.tobytes(),mtime=0)).decode())
    rows.append(dict(city='Combined', **summarize(np.concatenate(scores))))
    with (OUT/'results.csv').open('w', newline='') as out:
        table = csv.DictWriter(out, fieldnames=rows[0].keys())
        table.writeheader()
        table.writerows(rows)
    template = Path(__file__).with_name('cap-study.html').read_text(encoding='utf-8')
    data = dict(cities=cities, caps=CAPS, palette=palette, rows=rows)
    (OUT/'index.html').write_text(template.replace('/* STUDY */', json.dumps(data)), encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, default=Path('data'))
    parser.add_argument('--policy', type=Path, default=Path('.'))
    parser.add_argument('--score', action='store_true', help='Use already extracted inputs')
    parser.add_argument('--report', action='store_true', help='Render completed samples')
    parser.add_argument('states', nargs='*', choices=[*CITIES,'NJ'])
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True, parents=True)
    if args.report:
        report()
        return
    if not args.states or (args.score and 'NJ' in args.states):
        parser.error('Provide states to extract, or study cities to score')
    for state in args.states:
        start = time.monotonic()
        if args.score:
            g = score(args.data,state)
            g.tofile(OUT/f'{state}.f32')
            print(state, summarize(g))
        else:
            extract(args,state)
        print(state, round(time.monotonic()-start,1), 's', flush=True)


if __name__ == '__main__':
    main()

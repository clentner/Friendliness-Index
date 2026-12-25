"""Fixed-ground-area comparisons derived from the published national detail packs."""
import gzip
import hashlib
import json
import math

import numpy as np
from scipy.spatial import cKDTree

WORLD = 2**20
PACK = 2048
# First byte whose decoded walking score is at least 5.
HIGH = 1 + math.ceil(254 * math.log1p(5) / math.log(31))
HALF_WIDTH_M = 1000


def high_cells(folder, packs):
    """Read each merged detail grid once. Keep world addresses across pack seams."""
    chunks = []
    for key, name in sorted(packs.items()):
        z, x, y = map(int, key.split('/'))
        if z != 9:
            continue
        grid = np.frombuffer(gzip.decompress((folder / name).read_bytes()), 'u1')
        if grid.size != PACK**2:
            raise ValueError(f'Incomplete detail grid {key}')
        if grid.max() >= HIGH:
            ids = np.flatnonzero(grid >= HIGH)
            chunks.append(np.column_stack((x*PACK + ids % PACK, y*PACK + ids // PACK)))
    return np.concatenate(chunks) if chunks else np.empty((0, 2), dtype=int)


def core_shares(xy):
    """Percent of a ~2 km square scoring 5+ around each qualifying pixel."""
    mercator_y = np.pi * (1 - 2*(xy[:, 1] + .5)/WORLD)
    scale = (40075016.69 / WORLD) / np.cosh(mercator_y)
    radius = np.floor(HALF_WIDTH_M / scale)
    tree = cKDTree(xy)
    # Chebyshev distance selects a square. Include *all* cells in the
    # denominator, even water, unsnapped land and gaps in mapped coverage.
    count = tree.query_ball_point(xy, radius, p=np.inf, return_length=True)
    return 100 * count / (2*radius + 1)**2, scale, tree


def city_cores(xy):
    if not len(xy):
        return []
    share, scale, tree = core_shares(xy)
    # Retain local standouts, then space markers on screen. A weaker neighbor
    # can become visible on zooming in but never adds to the stronger score.
    hidden = share < 1
    peaks = []
    for i in np.argsort(-share, kind='stable'):
        if hidden[i]:
            continue
        peaks.append(i)
        hidden[tree.query_ball_point(xy[i], 4000 / scale[i])] = True

    result = []
    centers = xy[peaks]
    for j, i in enumerate(peaks):
        # MapLibre uses a 512 px world at zoom 0. Limit clutter at country scale.
        zoom = 1
        if j:
            distance = np.hypot(*(centers[:j] - centers[j]).T).min()
            # Smaller dots at country scale let nearby strong cores coexist.
            gap = 8 if share[i] >= 40 else 16
            zoom = math.ceil(math.log2(gap * WORLD / (512 * distance)))
        x, y = xy[i] + .5
        lon = x/WORLD*360 - 180
        lat = math.degrees(math.atan(math.sinh(math.pi*(1 - 2*y/WORLD))))
        result.append([round(lon, 6), round(lat, 6), round(float(share[i]), 1), min(7, max(1, zoom))])
    return result


def publish_cores(folder, manifest):
    cores = city_cores(high_cells(folder, manifest['packs']))
    blob = json.dumps(cores, separators=(',', ':')).encode()
    name = 'cores-' + hashlib.sha256(blob).hexdigest()[:24] + '.json'
    (folder / name).write_bytes(blob)
    manifest['cores'] = name

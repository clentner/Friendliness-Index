"""Continuous walking-access pyramid. Values use the detail grid's log scale."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256

import numpy as np
from scipy.ndimage import map_coordinates, maximum_filter, uniform_filter

WORLD = 256 * 2**9  # z9 samples
HALO = 8  # Covers the 1 km radius throughout the contiguous US.
RED_LIMIT = 229  # Last ordinary overview code. See web/national/tiles.js.


def area_mean(grid, step):
    """Count unsampled ground as zero access. Preserve wholly empty pixels."""
    blocks = grid.reshape(len(grid)//step, step, -1, step)
    total = np.maximum(blocks, 1).sum((1, 3), dtype='u2')
    return np.where(blocks.max((1, 3)), (total + step*step//2)//(step*step), 0).astype('u1')


def pool(grid, step):
    return grid.reshape(len(grid)//step, step, -1, step).max((1, 3))


def insert(groups, x, y, tile):
    n = len(tile)
    grid = groups.get((x//8, y//8))
    if grid is None:
        grid = groups[x//8, y//8] = np.zeros((8*n, 8*n), 'u1')
    r, c = (y % 8)*n, (x % 8)*n
    grid[r:r+n, c:c+n] = tile


def padded(groups, x, y):
    """Read a halo from shared edges and corners, including across state lines."""
    n = len(groups[x, y])
    out = np.zeros((n+2*HALO, n+2*HALO), 'u1')
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            grid = groups.get((x+dx, y+dy))
            if grid is None:
                continue
            i, j = HALO+dy*n, HALO+dx*n
            top, left = max(0, i), max(0, j)
            bottom, right = min(len(out), i+n), min(len(out), j+n)
            out[top:bottom, left:right] = grid[top-i:bottom-i, left-j:right-j]
    return out


def neighborhoods(grid, origin_y):
    """Scan overlapping squares at z9 centers before reducing to z8, z7 and z6."""
    center = grid[HALO:-HALO, HALO:-HALO]
    row, col = np.nonzero(center > 1)
    meters = (40075016.69/WORLD) / np.cosh(np.pi*(1-2*(origin_y+row+.5)/WORLD))
    # The integral image is linear between pixel boundaries along either axis.
    # Interpolating its corners weights partial edge cells by their actual area.
    integral = np.pad(np.maximum(grid, 1)-1, ((1, 0), (1, 0))).astype('i4')
    integral.cumsum(axis=0, out=integral)
    integral.cumsum(axis=1, out=integral)

    def corner(dy, dx):
        return map_coordinates(integral, (row+HALO+.5+dy, col+HALO+.5+dx),
                               order=1, output='f8')

    def average(width):
        r = width / (2*meters)
        total = corner(r, r) - corner(-r, r) - corner(r, -r) + corner(-r, -r)
        return total / (4*r*r*254)

    def reduce_window(mean, step):
        values = np.minimum(center, 1)
        values[row, col] = 1 + np.rint(254*mean)
        return pool(values, step)

    # Compare co-centered windows before pooling. Ramp from the palette's
    # midpoint to orange, and limit the lift by the wider area's own mean.
    local = average(500)
    yield reduce_window(local, 2)
    warmth = np.clip(3*(local-.5), 0, 1)
    for step, width, strength in [(4, 1000, .5), (8, 2000, 1)]:
        mean = average(width)
        weight = mean * warmth * strength
        mean += weight * np.maximum(0, local-mean)
        yield reduce_window(mean, step)


def with_detail(area, peaks, support=None):
    """Keep fine structure inside each pixel without painting surrounding ground."""
    # A peak alone can reach at most 1/3 of the log scale (56/100 after
    # display contrast). Warmer detail requires a strong nearby 2 km core.
    cap = 1/3 if support is None else np.maximum(1/3, (support.astype('f')-1)/254)
    detail = np.rint((np.maximum(peaks, 1)-1)*cap).astype('u1')
    return np.where(peaks, np.maximum(area, 1 + detail), 0).astype('u1')


def regional(cores, peaks, x, y):
    # Use adjacent cells only for context, at a fixed resolution. A cell
    # must supply its own block score regardless of the zoom or its neighbors.
    context = maximum_filter(padded(cores, x, y), size=3)
    return with_detail(cores[x, y], peaks, context[HALO:-HALO, HALO:-HALO])


def emphasize_core(grid, z):
    """Let a warm center show through nearby streets at intermediate scales."""
    # Tile zoom is camera zoom + 1. Work in the viewer's contrast scale so
    # the same shade of yellow starts the effect at every resolution.
    steps = {5: 1, 6: 2, 7: 3, 8: 3, 9: 3}.get(z, 0)
    if not steps:
        return grid
    codes = np.arange(256)
    x = np.maximum(codes-1, 0)/254
    ramp = x + min(1, (9-z)/3)*x*(1-x)
    if ramp[grid.max()] <= 2/3:
        return grid

    # Compact centers need help standing out. Where much of the surrounding
    # 9 x 9 area is warm already, preserve gaps between streets and districts.
    # Measure this once, before growing anything, including across pack edges.
    warmth = np.clip((ramp-2/3)*6, 0, 1).astype('f')
    density = uniform_filter(warmth[grid], size=9, mode='constant')
    out = grid.copy()
    for _ in range(steps):
        nearby = maximum_filter(out, size=3)
        # Always test the receiving cell against its original value. A gap
        # cannot carry color to the next street, even after multiple passes.
        cells = (nearby > out) & (nearby >= np.searchsorted(ramp, 2/3))
        cells &= (grid >= np.searchsorted(ramp, .18)) & (density < .30)
        local, peak, current = ramp[grid[cells]], ramp[nearby[cells]], ramp[out[cells]]
        weight = np.clip((local-.18)/.29, 0, 1) * warmth[nearby[cells]]
        weight *= np.minimum(1, (.30-density[cells])/.18)
        # Only the underlying area can reach the hottest band. Never spread that
        # extra color, even from a fully saturated neighbor.
        target = np.minimum(peak-.025, ramp[RED_LIMIT])
        value = current + weight*np.maximum(0, target-current)
        out[cells] = np.rint(np.interp(value, ramp, codes))
    return out


def write_intermediate(levels, z, write, cache=None):
    """Use unmodified neighbors for the margin of each independent plane."""
    for x, y in levels[0]:
        key = f'{z-3}/{x}/{y}'
        inputs = [groups[x, y] if z-offset < 5 else padded(groups, x, y)
                  for offset, groups in enumerate(levels)]
        if cache is not None:
            # Include edges and corners. A change across a state or pack
            # boundary can change a neighbor's color without changing its data.
            signature = tuple(sha256(grid).digest() for grid in inputs)
            if cache.get(key) == signature:
                continue
        planes = []
        for offset, source in enumerate(inputs):
            if z-offset < 5:
                planes.append(source)
            else:
                grid = emphasize_core(source, z-offset)
                planes.append(grid[HALO:-HALO, HALO:-HALO])
        write(key, pack(*planes))
        if cache is not None:
            cache[key] = signature


def overview_pack(grid):
    return pack(grid, pool(grid, 2), pool(grid, 4))


def pack(*levels):
    return np.concatenate([level.ravel() for level in levels])


def build_overviews(index, read, write, cache=None):
    """Store three independent resolutions together in each overview pack.

    During a rolling refresh, supply the previous index and reuse one cache
    for consecutive successful builds. A new process always rebuilds in full.
    """
    detail = [(key, name) for key, name in index.items() if key.startswith('9/')]
    means, peaks = {}, {}

    def reduce_detail(item):
        key, name = item
        _, x, y = map(int, key.split('/'))
        if cache is not None and key in cache and cache[key][0] == name:
            return x, y, *cache[key][1:]
        grid = read(name)
        mean, peak = area_mean(grid, 8), pool(grid, 16)
        if cache is not None:
            cache[key] = name, mean, peak
        return x, y, mean, peak

    with ThreadPoolExecutor(max_workers=2) as executor:
        for x, y, mean, peak in executor.map(reduce_detail, detail):
            insert(means, x, y, mean)
            insert(peaks, x, y, peak)

    cores, local, country = {}, {}, {}
    streets, districts = {}, {}
    for (x, y), grid in means.items():
        source = padded(means, x, y)
        if cache is None:
            z8, z7, z6 = neighborhoods(source, y*len(grid))
        else:
            signature = sha256(source).digest()
            if (x, y) not in cache or cache[x, y][0] != signature:
                cache[x, y] = signature, tuple(neighborhoods(source, y*len(grid)))
            z8, z7, z6 = cache[x, y][1]
        peak = peaks.pop((x, y))
        streets[x, y] = with_detail(z8, peak)
        districts[x, y] = with_detail(z7, pool(peak, 2))
        insert(cores, x, y, z6)
        insert(local, x, y, pool(peak, 4))

    write_intermediate((means, streets, districts), 9, write, cache)
    del means, streets, districts

    # Reduce before emphasizing. Even a very strong center cannot expand
    # recursively as the user zooms out to the country.
    regions, metros, states = {}, {}, {}
    for x, y in cores:
        grid = regional(cores, local[x, y], x, y)
        regions[x, y], metros[x, y], states[x, y] = grid, pool(grid, 2), pool(grid, 4)
        insert(country, x, y, pool(grid, 8))
    write_intermediate((regions, metros, states), 6, write, cache)

    for (x, y), grid in country.items():
        write(f'0/{x}/{y}', overview_pack(grid))

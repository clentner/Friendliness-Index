"""Continuous walking-access pyramid. Values use the detail grid's log scale."""
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from scipy.ndimage import map_coordinates

SIDE = 2048
WORLD = 256 * 2**9  # z9 samples
HALO = 16  # Covers both the 1 km radius and four coarse display pixels.


def area_mean(grid, step):
    """Count unsampled ground as zero access. Preserve wholly empty pixels."""
    blocks = grid.reshape(len(grid)//step, step, -1, step)
    total = np.maximum(blocks, 1).sum((1, 3), dtype='u2')
    return np.where(blocks.max((1, 3)), (total + step*step//2)//(step*step), 0).astype('u1')


def pool(grid, step):
    return grid.reshape(len(grid)//step, step, -1, step).max((1, 3))


def insert(groups, x, y, tile):
    grid = groups.get((x//8, y//8))
    if grid is None:
        grid = groups[x//8, y//8] = np.zeros((SIDE, SIDE), 'u1')
    r, c = (y % 8)*256, (x % 8)*256
    grid[r:r+256, c:c+256] = tile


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


def regional(grid, step, sigma):
    """Keep the strongest 2 km core legible when it fits inside a pixel."""
    values = pool(grid, step)
    # A small feather in display pixels. Take the strongest contribution, so
    # neighboring towns cannot brighten one another or spread into blank cells.
    signal = (np.maximum(values, 1) - 1).astype('f')
    for axis in (0, 1):
        a = np.moveaxis(signal, axis, 0)
        source = a.copy()
        for offset in range(1, 5):
            # A flatter center survives texture filtering at fractional zoom.
            # The steeper tails limit how far the color extends.
            weight = float(np.exp(-.5*(offset/sigma)**3))
            np.maximum(a[offset:], source[:-offset]*weight, out=a[offset:])
            np.maximum(a[:-offset], source[offset:]*weight, out=a[:-offset])
    return np.where(values, 1+np.rint(signal), 0).astype('u1')


def pack(*levels):
    return np.concatenate([level.ravel() for level in levels])


def build_overviews(index, read, write):
    """Store three independent resolutions together in each overview pack."""
    detail = [(key, name) for key, name in index.items() if key.startswith('9/')]
    means, cores, country = {}, {}, {}

    def reduce_detail(item):
        key, name = item
        _, x, y = map(int, key.split('/'))
        return x, y, area_mean(read(name), 8)

    with ThreadPoolExecutor(max_workers=2) as executor:
        for x, y, tile in executor.map(reduce_detail, detail):
            insert(means, x, y, tile)

    for (x, y), grid in means.items():
        z8, z7, z6 = neighborhoods(padded(means, x, y), y*SIDE)
        write(f'6/{x}/{y}', pack(grid, z8, z7))
        insert(cores, x, y, z6)

    for x, y in cores:
        grid = padded(cores, x, y)
        levels = []
        for step, sigma in [(1, 1.5), (2, 1.65), (4, 1.75)]:
            trim = HALO // step
            levels.append(regional(grid, step, sigma)[trim:-trim, trim:-trim])
        write(f'3/{x}/{y}', pack(*levels))
        insert(country, x, y, pool(cores[x, y], 8))

    for (x, y), grid in country.items():
        write(f'0/{x}/{y}', pack(*(regional(grid, step, 1.75) for step in (1, 2, 4))))

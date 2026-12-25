"""Select destinations and group mapped parts of one site before snapping."""
from collections import defaultdict

import numpy as np
from scipy.spatial import cKDTree
from shapely import STRtree
from shapely.geometry import Point, Polygon


def garden_candidate(tags, policy):
    kind = tags.get("garden:type", "")
    if kind in policy["exclude"] or tags.get("allotments") == "plot":
        return False
    if str(tags.get("name") or "").strip():
        return True
    return tags.get("leisure") == "garden" and kind in policy["standalone"]


def public_swimming(tags):
    """A pool name or a missing access tag alone is insufficient."""
    if tags.get("swimming_pool") in {"personal", "private", "residential"}:
        return False
    access = tags.get("access")
    if access not in {None, "yes", "public", "permissive", "designated", "customers"}:
        return False
    if access in {"yes", "public", "permissive", "designated"} or tags.get("swimming_pool") == "public":
        return True
    if tags.get("operator:type") in {"public", "government", "municipal"}:
        return True
    # Include paid facilities, but don't assume every hotel guest pool sells entry.
    return tags.get("fee") == "yes" or (
        tags.get("leisure") == "sports_centre" and bool(tags.get("opening_hours"))
        and bool(tags.get("name")))


def destination_kind(tags, config):
    """Independent amenities, attractions and shops retain their own identity."""
    kind = None
    for key, values in config["allow"].items():
        if key not in tags or ("*" not in values and tags[key] not in values):
            continue
        if key == "landuse" and tags[key] == "allotments":
            kind = "garden"
        elif key == "leisure" and tags[key] in {"garden", "miniature_golf", "playground"}:
            kind = tags[key]
        elif key == "leisure" and (tags[key] == "swimming_pool" or
                (tags[key] == "sports_centre" and tags.get("sport") == "swimming")):
            kind = "swimming"
        else:
            kind = "other"
            break
    if not kind or any(tags.get(k) in values for k, values in config["deny"].items()):
        return None
    if kind != "other" and (tags.get("access") in {"no", "private"} or
                            tags.get("foot") in {"no", "private", "use_sidepath"}):
        return None
    if kind == "garden" and not garden_candidate(tags, config.get("garden_sites", {"exclude": [], "standalone": []})):
        return None
    if kind == "swimming" and not public_swimming(tags):
        return None
    return kind


def site_geometry(coords):
    """Use a real closed boundary for containment, never a bounding box."""
    if len(coords) >= 4 and tuple(coords[0]) == tuple(coords[-1]):
        polygon = Polygon(coords)
        if polygon.is_valid and polygon.area:
            return polygon
    return Point(coords[0])


def outer_sites(features, fragments=()):
    """Yield one representative point per outer site, regardless of input order."""
    if not features:
        return
    keys = sorted(features)
    shapes = [features[key] for key in keys]
    tree = STRtree(shapes)
    for i, geom in enumerate(shapes):
        # Resolve coincident duplicates by stable OSM key.
        if any(i != j and (j < i or not geom.equals(shapes[j]))
               for j in tree.query(geom, predicate="covered_by")):
            continue
        point = geom.representative_point()
        # Tiny unnamed parts (e.g. greens) may cross a course outline by a
        # few vertices. Require both a much larger parent and substantial overlap.
        if keys[i] in fragments and geom.area and any(
                shapes[j].area >= 10 * geom.area and
                shapes[j].intersection(geom).area >= 0.8 * geom.area
                for j in tree.query(point, predicate="covered_by")):
            continue
        yield keys[i], (point.x, point.y)


def nearby_sites(points, names, radius):
    """Join close fragments in metres, retaining a real point from each group."""
    # Earth-centered coordinates avoid projection seams for state-wide imports.
    lon, lat = np.radians(points).T
    xyz = 6371000 * np.column_stack((np.cos(lat)*np.cos(lon), np.cos(lat)*np.sin(lon), np.sin(lat)))
    pairs = cKDTree(xyz).query_pairs(radius, output_type="ndarray")
    distances = np.linalg.norm(xyz[pairs[:, 0]] - xyz[pairs[:, 1]], axis=1)
    groups = {i: [i] for i in range(len(points))}
    owner = list(groups)
    labels = [name.strip().casefold() for name in names]
    # Shortest links first so an unnamed fragment joins its nearest named site.
    for idx in np.lexsort((pairs[:, 1], pairs[:, 0], distances)):
        a, b = (owner[j] for j in pairs[idx])
        if a == b or (labels[a] and labels[b] and labels[a] != labels[b]):
            continue
        members = groups[a] + groups[b]
        # Bound chaining across a long row of unrelated venues.
        if np.linalg.norm(np.ptp(xyz[members], axis=0)) > 150:
            continue
        for j in groups.pop(b):
            owner[j] = a
        groups[a] = members
        labels[a] = labels[a] or labels[b]
    for members in groups.values():
        if len(members) == 1:
            yield members[0]
            continue
        center = xyz[members].mean(axis=0)
        yield min(members, key=lambda i: (not names[i], np.linalg.norm(xyz[i]-center), i))


def resolve_sites(features, config):
    """Map OSM key -> (kind, name, WGS84 geometry) to one point per site."""
    by_kind = defaultdict(dict)
    for key, (kind, name, geometry) in features.items():
        by_kind[kind][key] = geometry
    for kind, shapes in by_kind.items():
        radius = config.get("site_spacing_m", {}).get(kind)
        fragments = {k for k in shapes if radius and not features[k][1].strip()}
        sites = list(outer_sites(shapes, fragments))
        if not radius or len(sites) < 2:
            yield from sites
            continue
        keys, points = zip(*sites)
        for i in nearby_sites(points, [features[k][1] for k in keys], radius):
            yield sites[i]

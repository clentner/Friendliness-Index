"""Classify garden destinations and collapse sections before graph snapping."""
from shapely import STRtree
from shapely.geometry import Point, Polygon


def garden_candidate(tags, policy):
    kind = tags.get("garden:type", "")
    if (kind in policy["exclude"] or tags.get("access") in {"no", "private"}
            or tags.get("foot") in {"no", "private", "use_sidepath"}
            or tags.get("allotments") == "plot"):
        return False
    if str(tags.get("name") or "").strip():
        return True
    return tags.get("leisure") == "garden" and kind in policy["standalone"]


def destination_kind(tags, config):
    """An independent use such as a cafe survives even with a garden tag."""
    garden = other = False
    for key, values in config["allow"].items():
        if key not in tags or ("*" not in values and tags[key] not in values):
            continue
        if (key, tags[key]) in (("leisure", "garden"), ("landuse", "allotments")):
            garden = True
        else:
            other = True
    if not (garden or other) or any(tags.get(k) in values for k, values in config["deny"].items()):
        return None
    if other:
        return "other"
    if garden_candidate(tags, config.get("garden_sites", {"exclude": [], "standalone": []})):
        return "garden"
    return None


def site_geometry(coords):
    """Use a real closed boundary for containment, never a bounding box."""
    if len(coords) >= 4 and tuple(coords[0]) == tuple(coords[-1]):
        polygon = Polygon(coords)
        if polygon.is_valid and polygon.area:
            return polygon
    return Point(coords[0])


def garden_sites(features):
    """Yield one representative point per outer site, regardless of input order."""
    if not features:
        return
    keys = sorted(features)
    shapes = [features[key] for key in keys]
    tree = STRtree(shapes)
    for i, geom in enumerate(shapes):
        # A coincident duplicate is resolved by stable OSM key. Partial overlap
        # and adjacent plots do not establish a parent/child relationship.
        for j in tree.query(geom, predicate="covered_by"):
            if i != j and (j < i or not geom.equals(shapes[j])):
                break
        else:
            point = geom.representative_point()
            yield keys[i], (point.x, point.y)

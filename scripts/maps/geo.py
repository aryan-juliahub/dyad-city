"""Shared geometry helpers: Overpass relation -> shapely polygon, projections."""
import json, unicodedata, re
from shapely.geometry import LineString, MultiPolygon, Polygon
from shapely.ops import polygonize, unary_union, transform
from pyproj import Transformer

_fwd = Transformer.from_crs("EPSG:4326", "EPSG:3763", always_xy=True)
_inv = Transformer.from_crs("EPSG:3763", "EPSG:4326", always_xy=True)
to_m = lambda g: transform(_fwd.transform, g)
to_ll = lambda g: transform(_inv.transform, g)


def relation_polygon(rel):
    """Assemble outer/inner way members of an Overpass `out geom` relation."""
    rings = {"outer": [], "inner": []}
    for m in rel["members"]:
        if m["type"] == "way" and "geometry" in m:
            role = "inner" if m.get("role") == "inner" else "outer"
            pts = [(p["lon"], p["lat"]) for p in m["geometry"]]
            if len(pts) >= 2:
                rings[role].append(LineString(pts))
    outer = unary_union(list(polygonize(unary_union(rings["outer"]))))
    if rings["inner"]:
        outer = outer.difference(unary_union(list(polygonize(unary_union(rings["inner"])))))
    return outer


def slug(name):
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)

"""Mean elevation per Sintra parish: Copernicus GLO-90 DEM via the Open-Meteo elevation API.

Samples a regular grid (SPACING m, ETRS89 / PT-TM06) inside each parish polygon.
Writes assets/raw/sintra/elevation_samples.json and assets/sintra_parish_elevation.json.
"""
import os, sys, json, time, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _env, geo
import numpy as np
from shapely.geometry import shape, Point
from shapely.prepared import prep

SPACING = 300.0
ROOT = _env.ROOT
feats = geo.load(os.path.join(ROOT, "sintra_parishes.geojson"))["features"]

pts = []
for f in feats:
    g = geo.to_m(shape(f["geometry"]))
    pg = prep(g)
    x0, y0, x1, y1 = g.bounds
    xs = np.arange(x0 + SPACING / 2, x1, SPACING)
    ys = np.arange(y0 + SPACING / 2, y1, SPACING)
    mine = [Point(x, y) for x in xs for y in ys if pg.contains(Point(x, y))]
    if len(mine) < 20:  # small parishes: densify so the mean is not a handful of points
        s = SPACING / 2
        mine = [Point(x, y) for x in np.arange(x0 + s / 2, x1, s) for y in np.arange(y0 + s / 2, y1, s)
                if pg.contains(Point(x, y))]
    for p in mine:
        ll = geo.to_ll(p)
        pts.append((f["properties"]["id"], round(ll.y, 5), round(ll.x, 5)))

elev = []
for i in range(0, len(pts), 100):
    chunk = pts[i:i + 100]
    url = ("https://api.open-meteo.com/v1/elevation?latitude=" + ",".join(str(p[1]) for p in chunk)
           + "&longitude=" + ",".join(str(p[2]) for p in chunk))
    for attempt in range(5):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                elev += json.load(r)["elevation"]
            break
        except Exception as e:
            time.sleep(5 * (attempt + 1))
    else:
        raise RuntimeError("Open-Meteo failed at chunk %d" % i)
    time.sleep(0.5)

samples = [{"id": p[0], "lat": p[1], "lon": p[2], "z": z} for p, z in zip(pts, elev)]
os.makedirs(os.path.join(ROOT, "raw", "sintra"), exist_ok=True)
with open(os.path.join(ROOT, "raw", "sintra", "elevation_samples.json"), "w") as f:
    json.dump(samples, f)
out = {}
for f in feats:
    pid = f["properties"]["id"]
    zs = np.array([s["z"] for s in samples if s["id"] == pid], dtype=float)
    out[pid] = {"z_mean": round(float(zs.mean()), 1), "z_min": float(zs.min()), "z_max": float(zs.max()),
                "z_p10": round(float(np.percentile(zs, 10)), 1), "z_p90": round(float(np.percentile(zs, 90)), 1),
                "n_samples": int(len(zs)), "grid_m": SPACING if len(zs) >= 20 else SPACING / 2}
with open(os.path.join(ROOT, "sintra_parish_elevation.json"), "w") as f:
    json.dump(out, f, indent=1)
for k, v in out.items():
    print(k, v)

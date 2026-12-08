import json, sys, time, urllib.request
from shapely.geometry import shape, Point

gj, out = sys.argv[1], sys.argv[2]
feats = json.load(open(gj))["features"]
step_lat, step_lon = 0.0018, 0.0023  # about 200 m x 200 m
res = {}
for f in feats:
    g = shape(f["geometry"])
    minx, miny, maxx, maxy = g.bounds
    pts = []
    y = miny + step_lat / 2
    while y < maxy:
        x = minx + step_lon / 2
        while x < maxx:
            if g.contains(Point(x, y)):
                pts.append((round(y, 5), round(x, 5)))
            x += step_lon
        y += step_lat
    elev = []
    for i in range(0, len(pts), 100):
        chunk = pts[i:i + 100]
        url = ("https://api.open-meteo.com/v1/elevation?latitude=" + ",".join(str(p[0]) for p in chunk)
               + "&longitude=" + ",".join(str(p[1]) for p in chunk))
        for attempt in range(5):
            try:
                with urllib.request.urlopen(url, timeout=60) as r:
                    elev += json.loads(r.read())["elevation"]
                break
            except Exception:
                time.sleep(3 * (attempt + 1))
        time.sleep(1)
    pid = f["properties"]["id"]
    res[pid] = {"z_mean": round(sum(elev) / len(elev), 1), "z_min": min(elev), "z_max": max(elev),
                "n_samples": len(elev), "samples": [[p[0], p[1], e] for p, e in zip(pts, elev)]}
    print(pid, res[pid]["z_mean"], res[pid]["z_min"], res[pid]["z_max"], len(elev))
json.dump(res, open(out, "w"))

import json, sys, time, urllib.request, urllib.parse

out = sys.argv[1]
queries = ["Reboleira", "Amadora Este", "Alfornelos", "Pontinha", "Amadora", "Damaia", "Queluz-Belas",
           "Benfica", "Santa Cruz - Damaia", "Monte Abraão", "Massamá-Barcarena"]
res = {}
for q in queries:
    params = urllib.parse.urlencode({"q": q, "format": "jsonv2", "limit": 15, "extratags": 1,
                                     "viewbox": "-9.30,38.80,-9.16,38.72", "bounded": 1})
    req = urllib.request.Request("https://nominatim.openstreetmap.org/search?" + params,
                                 headers={"User-Agent": "dyadcity-data-script/0.1"})
    with urllib.request.urlopen(req, timeout=60) as r:
        hits = json.loads(r.read())
    res[q] = [h for h in hits if h.get("category") in ("railway", "public_transport")]
    for h in res[q]:
        print(q, "|", h["name"], h["category"], h["type"], h["lat"], h["lon"], h.get("osm_type"), h.get("osm_id"),
              (h.get("extratags") or {}).get("station"), (h.get("extratags") or {}).get("network"))
    time.sleep(1.2)
json.dump(res, open(out, "w"), ensure_ascii=False, indent=1)

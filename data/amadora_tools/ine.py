import json, sys, time, urllib.request

out = sys.argv[1]
BASE = "https://www.ine.pt/ine/json_indicador/pindica.jsp?op=2&lang=PT&varcd={v}&Dim1=S7A2021&{q}"


def get(v, **dims):
    q = "&".join(f"{k}={x}" for k, x in dims.items())
    url = BASE.format(v=v, q=q)
    for attempt in range(6):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                d = json.loads(r.read())
            rows = d[0]["Dados"]["2021"]
            return url, rows
        except Exception as e:
            time.sleep(2 * (attempt + 1))
    return url, None


AM = ["1115", "111512", "111513", "111514", "111515", "111516", "111517"]
res = {"households_0011538": {}, "employed_by_workplace_0011702": {}, "workers_into_amadora_0011702": {}}
for g in AM:
    url, rows = get("0011538", Dim2=g, Dim3="T")
    res["households_0011538"][g] = {"url": url, "rows": rows}
    print("hh", g, rows and [(r["geodsg"], r["valor"]) for r in rows])
for g in AM:
    for d5 in ["T", "1", "2", "3", "4", "41106", "41111", "41110", "41116", "41107", "41105", "41115"]:
        url, rows = get("0011702", Dim2=g, Dim3="T", Dim4="1", Dim5=d5)
        res["employed_by_workplace_0011702"][f"{g}|{d5}"] = {"url": url, "rows": rows}
        print("emp", g, d5, rows and [(r["geodsg"], r.get("dim_5_t"), r["valor"]) for r in rows])
for g in ["PT", "1106", "1111", "1110", "1116", "1107", "1105", "1115", "111129", "111130", "111133", "111115",
          "111122", "111125", "111124", "111608", "111013", "111002", "110608", "110611"]:
    url, rows = get("0011702", Dim2=g, Dim3="T", Dim4="1", Dim5="41115")
    res["workers_into_amadora_0011702"][g] = {"url": url, "rows": rows}
    print("in", g, rows and [(r["geodsg"], r["valor"]) for r in rows])
json.dump(res, open(out, "w"), ensure_ascii=False, indent=1)

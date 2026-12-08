import json, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor

lo, hi, out = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]


def meta(i):
    c = f"{i:07d}"
    try:
        with urllib.request.urlopen(f"https://www.ine.pt/ine/json_indicador/pindicaMeta.jsp?varcd={c}&lang=PT", timeout=30) as r:
            d = json.loads(r.read())
        return c, d[0]["IndicadorNome"], d[0].get("UltimoPeriodo")
    except Exception:
        return None


with ThreadPoolExecutor(12) as ex:
    res = [r for r in ex.map(meta, range(lo, hi)) if r]
with open(out, "w") as f:
    for c, n, p in res:
        f.write(f"{c}\t{p}\t{n}\n")

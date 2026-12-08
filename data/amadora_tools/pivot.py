"""Decode the pivot cache of a DGEG xlsx and print rows for chosen municipalities."""
import sys, zipfile, re
import xml.etree.ElementTree as ET

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
path = sys.argv[1]
want = set(sys.argv[2:])
z = zipfile.ZipFile(path)
defn = ET.fromstring(z.read("xl/pivotCache/pivotCacheDefinition1.xml"))
fields = []
for cf in defn.find("m:cacheFields", NS):
    items = cf.find("m:sharedItems", NS)
    shared = [] if items is None else [c.get("v") for c in items]
    fields.append((cf.get("name"), shared))
print([f[0] for f in fields])
rec = ET.fromstring(z.read("xl/pivotCache/pivotCacheRecords1.xml"))
rows = []
for r in rec:
    vals = []
    for i, c in enumerate(r):
        tag = c.tag.split("}")[1]
        if tag == "x":
            vals.append(fields[i][1][int(c.get("v"))])
        else:
            vals.append(c.get("v"))
    rows.append(vals)
for v in rows:
    if any(x in want for x in v):
        print(v)

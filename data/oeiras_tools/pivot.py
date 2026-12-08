"""Extract pivot-cache records for given municipalities from a DGEG xlsx.

usage: python3 -I pivot.py file.xlsx out.json Oeiras [Lisboa ...]
"""
import zipfile, sys, json
import xml.etree.ElementTree as ET

M = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
path, out, *munis = sys.argv[1:]
z = zipfile.ZipFile(path)
defn = ET.fromstring(z.read('xl/pivotCache/pivotCacheDefinition1.xml'))
fields = []
for cf in defn.iter(M + 'cacheField'):
    si = cf.find(M + 'sharedItems')
    items = [] if si is None else [x.get('v') for x in si]
    fields.append((cf.get('name'), items))
names = [f[0] for f in fields]
rows = []
for _, el in ET.iterparse(z.open('xl/pivotCache/pivotCacheRecords1.xml')):
    if el.tag != M + 'r':
        continue
    vals = []
    for i, c in enumerate(el):
        if c.tag == M + 'x':
            vals.append(fields[i][1][int(c.get('v'))])
        elif c.tag == M + 'm':
            vals.append(None)
        else:
            vals.append(c.get('v'))
    el.clear()
    rec = dict(zip(names, vals))
    if any(str(v).strip() in munis for v in rec.values()):
        rows.append(rec)
json.dump({'fields': names, 'records': rows}, open(out, 'w'), ensure_ascii=False, indent=0)
print(names)
print(len(rows))
for r in rows[:3]:
    print(r)

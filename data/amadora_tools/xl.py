import sys, openpyxl

for path in sys.argv[1:]:
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    print("==", path, wb.sheetnames)
    for ws in wb.worksheets:
        rows = list(ws.iter_rows(values_only=True))
        print("--", ws.title, len(rows))
        for r in rows[:8]:
            print("   ", r)
        for r in rows:
            if any(isinstance(c, str) and c.strip().lower() in ("amadora", "lisboa") for c in r):
                print(" *", r)

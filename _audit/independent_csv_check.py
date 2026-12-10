"""
Independent verification script (Nghiem thu 5):
Does NOT reuse sync_report_check.py functions.
Checks every row in bao_cao_doi_chieu_so.csv labeled 'Khong phai so lieu thuc nghiem'
to confirm NO experimental numbers (3+ decimals, '%', integers >= 100 except years/ports/refs/UI limits) are misclassified.
"""
import csv
import pathlib
import re

CSV_PATH = pathlib.Path('_audit/bao_cao_doi_chieu_so.csv')
rows = list(csv.DictReader(CSV_PATH.open('r', encoding='utf-8-sig')))

non_exp = [r for r in rows if r['loai'] == 'Khong phai so lieu thuc nghiem']
suspect = []

for r in non_exp:
    so = r['so'].strip()
    val = float(r['gia_tri'])
    reason = r['nguon_tim_thay']

    # Rule A: any '%' value
    if '%' in so:
        suspect.append((r, 'contains %'))
        continue

    # Rule B: >= 3 decimal places (excluding known software versions like 3.12.10 or URL/DOI)
    if ',' in so:
        dec_part = so.split(',')[1]
        if len(dec_part) >= 3:
            suspect.append((r, '>=3 decimal places'))
            continue

    # Rule C: integer >= 100 (excluding years 1990..2030, port 8502, UI limits 100 MB / 300.000 / 2.000, ref/DOI/page numbers)
    if val >= 100 and val == int(val):
        allowed_reasons = {
            'Năm / ngày giờ hệ thống',
            'URL / cổng / mã tài liệu tham khảo / mã môn học',
            'Số trang / tập tài liệu tham khảo',
            'Giới hạn cấu hình giao diện web',
        }
        if reason not in allowed_reasons:
            suspect.append((r, 'integer >= 100 without allowed non-experimental reason'))

print(f'Total rows checked: {len(rows)}')
print(f'Non-experimental rows checked: {len(non_exp)}')
print(f'Suspect experimental numbers in non-experimental: {len(suspect)}')
for r, why in suspect[:20]:
    print('  SUSPECT:', why, r)

# Also verify every 'Khop output notebook' row has non-empty o_notebook
khop = [r for r in rows if r['loai'] == 'Khop output notebook']
empty_cell = [r for r in khop if not r.get('o_notebook', '').strip()]
print(f'Khop rows: {len(khop)} | Missing o_notebook: {len(empty_cell)}')
assert len(suspect) == 0, f'Found {len(suspect)} suspect rows!'
assert len(empty_cell) == 0, f'Found {len(empty_cell)} khop rows missing o_notebook!'
print('INDEPENDENT CSV VERIFICATION: PASS (0 suspect rows, 0 missing o_notebook).')

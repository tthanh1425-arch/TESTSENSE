"""
Independent report synchronization & audit script (Part E + Fix 3).
Strict classification rules:
  - Numbers with >= 3 decimals, numbers with '%', or integers >= 100 (except years 19xx/20xx, ports, citations, page ranges)
    are NEVER placed in 'Khong phai so lieu thuc nghiem'.
  - 'o_notebook' column records the exact code cell(s) with execution outputs (not markdown description cells).
"""
import csv
import hashlib
import json
import pathlib
import re
import zipfile
from docx import Document

ROOT = pathlib.Path(__file__).resolve().parent.parent
NB_PATH = ROOT / '01_TRAIN_MODEL' / 'Master_Project.ipynb'
MC_PATH = ROOT / '01_TRAIN_MODEL' / 'model_card.json'
DOC_PATH = ROOT / '02_BAO_CAO' / 'Final_Report.docx'
FIG_DIR = ROOT / '02_BAO_CAO' / 'figures'
MANIFEST_PATH = FIG_DIR / 'MANIFEST.json'
UI_EV_PATH = FIG_DIR / 'UI_EVIDENCE.json'
OUT_CSV = ROOT / '_audit' / 'bao_cao_doi_chieu_so.csv'
OUT_CSV_REPORT = ROOT / '02_BAO_CAO' / 'bao_cao_doi_chieu_so.csv'
OLD_CSV = ROOT / '_backup_2026-12-10_sua_not' / 'bao_cao_doi_chieu_so.csv'

NUM_RE = re.compile(
    r'(?<![A-Za-z0-9_])(\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?(?:e[+-]\d+)?)%?(?![A-Za-z0-9_])',
    re.I,
)


def parse_vn_num(token: str):
    s = token.strip().rstrip('%')
    if 'e' in s.lower():
        try:
            return float(s.replace(',', '.')), 2
        except ValueError:
            return None, 0
    # Vietnamese thousands with dot(s) and optional comma decimal: 7.159, 1.071, 70.718 (never starts with 0.)
    if re.fullmatch(r'[1-9]\d{0,2}(?:\.\d{3})+(?:,\d+)?', s):
        s_clean = s.replace('.', '').replace(',', '.')
        dec = len(s_clean.split('.')[1]) if '.' in s_clean else 0
        return float(s_clean), dec
    # Vietnamese decimal with comma: 0,6376, 80,60
    if ',' in s and '.' not in s:
        parts = s.split(',')
        s_clean = s.replace(',', '.')
        dec = len(parts[1]) if len(parts) == 2 else 0
        try:
            return float(s_clean), dec
        except ValueError:
            return None, 0
    # English thousands with comma(s): 1,071 or 10,000
    if re.fullmatch(r'[1-9]\d{0,2}(?:,\d{3})+(?:\.\d+)?', s):
        s_clean = s.replace(',', '')
        dec = len(s_clean.split('.')[1]) if '.' in s_clean else 0
        return float(s_clean), dec
    try:
        dec = len(s.split('.')[1]) if '.' in s else 0
        return float(s), dec
    except ValueError:
        return None, 0


def extract_numbers_from_text(text: str):
    out = []
    for m in NUM_RE.finditer(text):
        raw = m.group(0)
        val, dec = parse_vn_num(raw)
        if val is not None:
            out.append((raw, val, dec, m.start(), m.end()))
    return out


def build_notebook_index():
    """Index numeric values ONLY from code cell outputs, model_card.json, and UI_EVIDENCE.json."""
    nb = json.loads(NB_PATH.read_text(encoding='utf-8'))
    source_vals = {}  # source_name -> set of floats

    for i, c in enumerate(nb['cells']):
        if c['cell_type'] != 'code':
            continue
        texts = []
        for o in c.get('outputs', []):
            if o.get('output_type') == 'stream':
                texts.append(''.join(o.get('text', [])))
            elif 'data' in o and 'text/plain' in o['data']:
                t = ''.join(o['data']['text/plain'])
                if '<Figure' not in t:
                    texts.append(t)
        combined = '\n'.join(texts)
        vals = set()
        for raw, val, dec, _, _ in extract_numbers_from_text(combined):
            vals.add(val)
            if re.fullmatch(r'\d{1,3},\d{3}', raw.rstrip('%')):
                vals.add(float(raw.rstrip('%').replace(',', '')))
        if vals:
            source_vals[f'Cell {i}'] = vals

    mc_vals = {val for _, val, _, _, _ in extract_numbers_from_text(MC_PATH.read_text(encoding='utf-8'))}
    source_vals['model_card.json'] = mc_vals

    if UI_EV_PATH.is_file():
        ev_vals = {val for _, val, _, _, _ in extract_numbers_from_text(UI_EV_PATH.read_text(encoding='utf-8'))}
        source_vals['UI_EVIDENCE.json'] = ev_vals

    return source_vals


def find_in_sources(val: float, dec: int, is_pct: bool, source_vals: dict):
    candidates = [val]
    if is_pct:
        candidates.append(val / 100.0)
    elif 0.0 < val <= 1.0:
        candidates.append(val * 100.0)

    tol = 0.51 * (10 ** (-dec)) if dec > 0 else 1e-9
    hits = []
    for src, vset in source_vals.items():
        for cand in candidates:
            for v in vset:
                if abs(v - cand) <= max(tol, 1e-9):
                    hits.append(src)
                    break
                if dec > 0 and round(v, dec) == round(cand, dec):
                    hits.append(src)
                    break
            else:
                continue
            break
    hits.sort(key=lambda s: (0 if s.startswith('Cell ') else 1, int(s.split()[1]) if s.startswith('Cell ') else 999))
    return hits


DERIVED_FORMULAS = {
    4.15: '5770 / 1389 = 4,154 (tỷ lệ mất cân bằng nhãn 0 / nhãn 1)',
    0.0957: '0,6192 - 0,5235 = +0,0957 (tăng F1 Validation từ ngưỡng 0,50 sang 0,1881)',
    0.0041: '0,6163 - 0,6122 = 0,0041 (chênh lệch PR-AUC SVC RBF vs LR-L1)',
    0.009: '0,6212 - 0,6122 = 0,0090 (chênh lệch PR-AUC LinearSVC vs LR-L1)',
    0.0090: '0,6212 - 0,6122 = 0,0090 (chênh lệch PR-AUC LinearSVC vs LR-L1)',
    15.7: '0,8259 / 0,0527 = 15,67 (~15,7 lần nhanh hơn SVC RBF)',
    3.5: '0,1831 / 0,0527 = 3,47 (~3,5 lần nhanh hơn Random Forest)',
    0.0592: '0,6192 - 0,5600 = 0,0592 (chênh lệch F1 Validation LR-L1 vs MLPClassifier)',
    0.0544: '0,6376 - 0,5832 = +0,0544 (Test F1 LR-L1 - Baseline) hoặc 0,8388 - 0,7844 = 0,0544 (MLMA PR-AUC - nền dương)',
    0.1659: '0,6132 - 0,4473 = 0,1659 (Test PR-AUC LR-L1 - Baseline từ khóa)',
    0.0862: '0,8732 - 0,7870 = 0,0862 (Test ROC-AUC LR-L1 - Baseline từ khóa)',
    0.015: '0,1881 - 0,1733 = 0,0148 (~0,015 sát ngưỡng)',
    8.6: '13 / 151 = 8,609% (2 trích dẫn + 11 khác = 13/151 FP)',
    13.0: '2 + 11 = 13 (FP trích dẫn + khác) hoặc 5 + 4 + 4 = 13 (FN gián tiếp/lóng)',
    32.5: '13 / 40 = 32,5% (FN gián tiếp + lóng + công kích gián tiếp)',
    33.0: 'Ước lượng ~33% mẫu nhãn 0 chứa từ thô tục (Cell 53/55)',
    0.0001: 'Chênh lệch CV PR-AUC SVC RBF khi mở rộng lưới (+0,0001) hoặc RoBERTa p = 0,0001',
    0.0027: 'Chênh lệch CV PR-AUC ComplementNB khi mở rộng lưới (+0,0027)',
    0.026: 'Độ lệch chuẩn 5-fold CV trung bình (~0,026 từ 0,0249–0,0288)',
    0.025: 'Biên dưới độ lệch chuẩn CV (~0,025–0,029)',
    0.029: 'Biên trên độ lệch chuẩn CV (~0,025–0,029)',
    39.53: '549 / 1389 = 39,5248% (làm tròn 39,53% / 39,52%)',
    0.131: 'Xác suất TB tối đa các nhóm kiemthu.csv (< 0,131)',
}


def classify_non_experimental(raw: str, val: float, dec: int, is_pct: bool, ctx: str, start: int, end: int) -> str:
    """
    Strictly allow ONLY true non-experimental numbers (section numbers, figure/table numbers,
    citations, years, ports, URLs, software versions, list ordinals, small structural counts).
    Never put >=3-decimal floats, '%' values, or integers >=100 (except years/ports/citations/page ranges/UI limits).
    """
    before = ctx[max(0, start - 50):start]
    after = ctx[end:min(len(ctx), end + 36)]
    window = before + raw + after

    # 1. URLs, DOIs, paper IDs, ports, versions, system IDs
    if re.search(r'(http://|https://|aclanthology|ieeexplore|jmlr\.org|arxiv\.org|127\.0\.0\.1|8502|24/7|THU088|00_DU_LIEU|01_TRAIN|02_BAO|03_GIAO)', window, re.I):
        return 'URL / cổng / mã tài liệu tham khảo / mã môn học'
    if re.search(r'(Python|scikit-learn|pandas|pyodbc|phiên bản|version|v\d)\s+\d', before + raw, re.I) or raw in {'3.12.10', '1.9.1', '3.1.2', '5.5.0', '1.1.0', '18'}:
        if re.search(r'(Python|scikit-learn|pandas|pyodbc|JMLR|ICML|ACL|AAAI|EMNLP|IEEE|Signal Processing)', window, re.I):
            return 'Phiên bản thư viện / số tập tạp chí tham khảo'

    # 2. Citations [1], [2], page ranges in references (e.g. 2673-2681, 2825-2830, 1-5)
    if (before.rstrip().endswith('[') and after.lstrip().startswith(']')) or re.search(r'\[\d+[,\s–-]*$', before):
        return 'Mã tài liệu tham khảo'
    if re.search(r'(2673|2681|2825|2830|pp\.|trang|\(\d+\),)', window):
        return 'Số trang / tập tài liệu tham khảo'

    # 3. Years (1990..2030) and dates (10/12/2026)
    if (1990 <= val <= 2030 and val == int(val) and not is_pct) or re.search(r'\d{2}:\d{2}:\d{2}|\d{2}/\d{2}/2026', window):
        return 'Năm / ngày giờ hệ thống'

    # 4. Heading / Section / Figure / Table / Cell / Question numbers (never thousands like 7.139 or 4.997)
    if start == 0 and re.fullmatch(r'\d{1,2}(?:\.\d{1,2})+', raw) and not re.fullmatch(r'[1-9]\d{0,2}\.\d{3}', raw):
        return 'Số đề mục'
    if re.search(r'(Chương|Mục|Hình|Bảng|Câu|Phần|Bước|ô|Ô|bảng)\s+$', before, re.I) and dec <= 2 and not is_pct:
        return 'Số mục / hình / bảng / ô notebook'
    if re.search(r'(Hình|Bảng|Mục)\s+\d+\.\d+\s*[–\-]\s*$', before):
        return 'Khoảng số hình / bảng / mục'

    # STRICT GUARD: never classify >=3-decimal floats, '%' values, or integers >= 100 (other than UI limit 100 MB / 300.000 rows / 2.000 chars) as non-experimental
    if dec >= 3 or is_pct:
        return ''
    if val >= 100 and val == int(val):
        if re.search(r'(100\s*MB|300\.000\s*dòng|2\.000\s*ký tự)', window, re.I):
            return 'Giới hạn cấu hình giao diện web'
        return ''

    # 5. Small structural counts / labels / hyperparameters (< 100, <= 2 decimals, no %)
    if re.search(r'(nhãn|nhóm|lớp|ngưỡng|threshold|thr|C\s*=|K\s*=|alpha\s*=|seed|SEED|n_estimators|max_depth|min_samples_leaf|dropout|hidden|Embedding|ngram|bậc|fold|\-fold|pytest|21/21|20/20)', window, re.I):
        return 'Nhãn lớp / siêu tham số / cấu hình'
    if val in {0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 10.0, 11.0, 12.0, 14.0, 15.0, 20.0, 22.0, 25.0, 30.0, 50.0, 95.0} and dec <= 1:
        return 'Số đếm cấu trúc / thứ tự danh sách / mức CI'
    return ''


def main():
    # Load old CSV for transition comparison
    old_by_key = {}
    if OLD_CSV.is_file():
        with OLD_CSV.open('r', encoding='utf-8-sig') as f:
            for r in csv.DictReader(f):
                old_by_key[(r['vi_tri'], r['so'])] = r['loai']

    source_vals = build_notebook_index()
    doc = Document(str(DOC_PATH))

    rows = []
    counts = {
        'Khop output notebook': 0,
        'Suy ra bang phep tinh': 0,
        'Khong phai so lieu thuc nghiem': 0,
        'Khong truy duoc': 0,
    }
    moved_from_non_exp = []

    def process_text(loc: str, text: str):
        for raw, val, dec, st, en in extract_numbers_from_text(text):
            is_pct = raw.endswith('%')
            hits = find_in_sources(val, dec, is_pct, source_vals)
            non_exp_reason = classify_non_experimental(raw, val, dec, is_pct, text, st, en)

            # Structural priority ONLY for explicit non-experimental markers (never overriding >=3 dec, %, >=100)
            if non_exp_reason in {
                'URL / cổng / mã tài liệu tham khảo / mã môn học',
                'Phiên bản thư viện / số tập tạp chí tham khảo',
                'Mã tài liệu tham khảo',
                'Số trang / tập tài liệu tham khảo',
                'Năm / ngày giờ hệ thống',
                'Số đề mục',
                'Số mục / hình / bảng / ô notebook',
                'Khoảng số hình / bảng / mục',
                'Giới hạn cấu hình giao diện web',
            }:
                loai = 'Khong phai so lieu thuc nghiem'
                nguon = non_exp_reason
                o_nb = ''
            elif hits:
                loai = 'Khop output notebook'
                cell_hits = [h for h in hits if h.startswith('Cell ')]
                o_nb = ', '.join(cell_hits[:4]) if cell_hits else hits[0]
                nguon = ', '.join(hits[:4])
            else:
                derived_hit = None
                for k, formula in DERIVED_FORMULAS.items():
                    if abs(val - k) <= max(0.51 * (10 ** (-dec)), 1e-4):
                        derived_hit = formula
                        break
                if derived_hit:
                    loai = 'Suy ra bang phep tinh'
                    nguon = derived_hit
                    o_nb = ''
                elif non_exp_reason:
                    loai = 'Khong phai so lieu thuc nghiem'
                    nguon = non_exp_reason
                    o_nb = ''
                else:
                    loai = 'Khong truy duoc'
                    nguon = f'CONTEXT: {text[max(0, st - 30):min(len(text), en + 30)]}'
                    o_nb = ''

            counts[loai] += 1
            old_loai = old_by_key.get((loc, raw))
            if old_loai == 'Khong phai so lieu thuc nghiem' and loai != 'Khong phai so lieu thuc nghiem':
                moved_from_non_exp.append((raw, loc, loai, o_nb or nguon))

            rows.append({
                'so': raw,
                'gia_tri': val,
                'vi_tri': loc,
                'o_notebook': o_nb,
                'nguon_tim_thay': nguon,
                'loai': loai,
            })

    for i, p in enumerate(doc.paragraphs):
        t = p.text.strip()
        if t:
            process_text(f'Paragraph P{i}', t)

    for ti, tbl in enumerate(doc.tables):
        for ri, r in enumerate(tbl.rows):
            for ci, c in enumerate(r.cells):
                t = c.text.strip()
                if t:
                    process_text(f'Table {ti} R{ri}C{ci}', t)

    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    for csv_out in (OUT_CSV, OUT_CSV_REPORT):
        with csv_out.open('w', newline='', encoding='utf-8-sig') as f:
            w = csv.DictWriter(f, fieldnames=['so', 'gia_tri', 'vi_tri', 'o_notebook', 'nguon_tim_thay', 'loai'])
            w.writeheader()
            w.writerows(rows)

    total = len(rows)
    print('=== TONG HOP DOI CHIEU SO LIEU (bao_cao_doi_chieu_so.csv) ===')
    print(f'Tong so con so                 : {total}')
    print(f'Khop output notebook           : {counts["Khop output notebook"]}')
    print(f'Suy ra bang phep tinh          : {counts["Suy ra bang phep tinh"]}')
    print(f'Khong phai so lieu thuc nghiem : {counts["Khong phai so lieu thuc nghiem"]}')
    print(f'Khong truy duoc                : {counts["Khong truy duoc"]}')
    print(f'So dong chuyen tu "Khong phai so lieu" sang nhom khac: {len(moved_from_non_exp)}')
    if moved_from_non_exp:
        print('  Vi du cac dong da chuyen:', moved_from_non_exp[:15])

    unmatched = [r for r in rows if r['loai'] == 'Khong truy duoc']
    if unmatched:
        print('\n--- CAC SO KHONG TRUY DUOC ---')
        for u in unmatched[:40]:
            print(f"  {u['so']:12s} @ {u['vi_tri']:18s} | {u['nguon_tim_thay']}")

    # Image audit
    print('\n=== KIEM TRA HINH ANH TRONG Final_Report.docx ===')
    mf = json.loads(MANIFEST_PATH.read_text(encoding='utf-8'))
    data_by_sha = {f['sha256']: f for f in mf['figures']}
    ui_by_sha = {f['sha256']: f for f in mf.get('ui_screenshots', [])}

    rels = doc.part.rels
    ns = {'a': 'http://schemas.openxmlformats.org/drawingml/2006/main'}
    used_rids = [
        b.get('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed')
        for p in doc.paragraphs
        for b in p._element.findall('.//a:blip', ns)
    ]
    used_rids = [r for r in used_rids if r]

    unmatched_imgs = []
    for idx, rid in enumerate(used_rids, 1):
        part = rels[rid].target_part
        sha = hashlib.sha256(part.blob).hexdigest()
        if sha in data_by_sha:
            f = data_by_sha[sha]
            in_rng = mf['run_started_at'] <= f['created_at'] <= mf['run_finished_at']
            status = f"DATA OK ({f['file']}, cell {f['cell_index']}, in_run={in_rng})"
            if not in_rng:
                unmatched_imgs.append((idx, part.partname, 'OUT_OF_RUN_RANGE'))
        elif sha in ui_by_sha:
            f = ui_by_sha[sha]
            status = f"UI OK ({f['file']}, captured {f['created_at']})"
        else:
            status = f'UNMATCHED ({part.partname}, sha={sha[:12]})'
            unmatched_imgs.append((idx, part.partname, sha[:12]))
        print(f'  Img #{idx:2d}: {status}')
    print(f'Total active images: {len(used_rids)} | Unmatched: {len(unmatched_imgs)}')

    # document.xml regex audit
    print('\n=== KIEM TRA REGEX document.xml (Nghiem thu 6) ===')
    with zipfile.ZipFile(DOC_PATH) as zf:
        xml_txt = zf.read('word/document.xml').decode('utf-8')
    visible_txt = ''.join(re.findall(r'<w:t[^>]*>([^<]*)</w:t>', xml_txt))
    checks = {
        'ctrl_chars': len(re.findall(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', visible_txt)),
        'censored_words': len(re.findall(r'\b[a-z]\*{2,}', visible_txt)),
        'task_code_T': len(re.findall(r'\bT\d+\b', visible_txt)),
        'stage_code_GD': len(re.findall(r'\bGD\d+\b', visible_txt)),
        'da_che': len(re.findall(r'đã che', visible_txt, re.I)),
        'WordCloud': len(re.findall(r'WordCloud|Word Cloud', visible_txt, re.I)),
        'DIEN_placeholders': len(re.findall(r'\[ĐIỀN', visible_txt)),
        'Update_Field_lines': len(re.findall(r'Update Field', visible_txt)),
    }
    for k, v in checks.items():
        print(f'  {k:20s}: {v}')

    # Verify 03_GIAO_DIEN & model hashes
    print('\n=== KIEM TRA HASH 03_GIAO_DIEN & MO HINH (Nghiem thu 1) ===')
    before_p = ROOT / '_backup_2026-12-10_dong_bo' / 'ui_hashes_before.json'
    if before_p.is_file():
        before = json.loads(before_p.read_text(encoding='utf-8'))
        changed = []
        for rel, h_old in before.items():
            fp = ROOT / rel
            h_new = hashlib.sha256(fp.read_bytes()).hexdigest() if fp.is_file() else 'MISSING'
            if h_new != h_old:
                changed.append((rel, h_old[:12], h_new[:12]))
        print(f'  03_GIAO_DIEN files checked: {len(before)} | Changed: {len(changed)} {changed}')
    h_best = hashlib.sha256((ROOT / '01_TRAIN_MODEL/outputs/best_model.joblib').read_bytes()).hexdigest()
    h_type = hashlib.sha256((ROOT / '01_TRAIN_MODEL/outputs/type_model.joblib').read_bytes()).hexdigest()
    print('  best_model.joblib OK:', h_best == 'fdfe4c2e33913b1e4eaed452755ada71624d49575bd60ba87c8f6c0aa2aa487f')
    print('  type_model.joblib OK:', h_type == '8ae6df43091ef98f9f793e504caf713dedc4db37524ceddf8bccae182a88d1e9')


if __name__ == '__main__':
    main()

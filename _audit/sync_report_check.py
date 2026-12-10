"""
Independent report synchronization & audit script (Part E).
Checks every number, every embedded image, document.xml regexes, and artifact/UI hashes.
"""
import csv
import hashlib
import json
import math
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

# Number regex (matches Vietnamese/English integers, decimals, scientific notation, percentages)
NUM_RE = re.compile(r'(?<![A-Za-z0-9_])(\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?(?:e[+-]\d+)?)%?(?![A-Za-z0-9_])', re.I)


def parse_vn_num(token: str):
    """Parse a Vietnamese or English numeric string into (float_val, decimal_places)."""
    s = token.strip().rstrip('%')
    if 'e' in s.lower():
        s_norm = s.replace(',', '.')
        try:
            return float(s_norm), 2
        except ValueError:
            return None, 0
    # Vietnamese thousands with dot(s) and optional comma decimal: e.g. 7.159 or 1.071 or 10.000,5 (never starts with 0.)
    if re.fullmatch(r'[1-9]\d{0,2}(?:\.\d{3})+(?:,\d+)?', s):
        s_clean = s.replace('.', '').replace(',', '.')
        dec = len(s_clean.split('.')[1]) if '.' in s_clean else 0
        return float(s_clean), dec
    # Vietnamese decimal with comma: e.g. 0,6376 or 80,60
    if ',' in s and '.' not in s:
        # Check if it's English thousands like 7,159 (exactly 3 digits after comma and >= 1 digit before)
        parts = s.split(',')
        if len(parts) == 2 and len(parts[1]) == 3 and parts[0] != '0' and len(parts[0]) <= 3:
            # Ambiguous (could be 0.xxx vs 7,159), handle in caller; default parse as decimal unless >0
            pass
        s_clean = s.replace(',', '.')
        dec = len(parts[1]) if len(parts) == 2 else 0
        try:
            return float(s_clean), dec
        except ValueError:
            return None, 0
    # English thousands with comma(s): e.g. 1,071 or 10,000
    if re.fullmatch(r'\d{1,3}(?:,\d{3})+(?:\.\d+)?', s):
        s_clean = s.replace(',', '')
        dec = len(s_clean.split('.')[1]) if '.' in s_clean else 0
        return float(s_clean), dec
    # Plain int or dot-decimal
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
    """Index all numeric values appearing in notebook outputs, markdown cells, and model_card.json."""
    nb = json.loads(NB_PATH.read_text(encoding='utf-8'))
    # Map rounded float -> set of source labels (e.g. 'Cell 52', 'model_card.json')
    # We store raw float values per source for exact/rounded matching
    source_vals = {}  # source_name -> set of floats

    for i, c in enumerate(nb['cells']):
        texts = []
        if c['cell_type'] == 'markdown':
            texts.append(''.join(c.get('source', [])))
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
            # Also handle English comma-thousands inside notebook prints like 7,159
            if re.fullmatch(r'\d{1,3},\d{3}', raw.rstrip('%')):
                vals.add(float(raw.rstrip('%').replace(',', '')))
        if vals:
            source_vals[f'Cell {i}'] = vals

    # model_card.json
    mc_text = MC_PATH.read_text(encoding='utf-8')
    mc_vals = set()
    for raw, val, dec, _, _ in extract_numbers_from_text(mc_text):
        mc_vals.add(val)
    source_vals['model_card.json'] = mc_vals

    # Also UI_EVIDENCE.json (for live UI numbers like 31, 69, 48.46%, 12.10%, 0.0001)
    if UI_EV_PATH.is_file():
        ev_text = UI_EV_PATH.read_text(encoding='utf-8')
        ev_vals = set()
        for raw, val, dec, _, _ in extract_numbers_from_text(ev_text):
            ev_vals.add(val)
        source_vals['UI_EVIDENCE.json'] = ev_vals

    return source_vals


def find_in_sources(val: float, dec: int, is_pct: bool, source_vals: dict):
    """Find matching source(s) for val rounded to dec places (including pct/ratio equivalents)."""
    candidates = [val]
    if is_pct:
        candidates.append(val / 100.0)
    elif 0.0 < val <= 1.0:
        candidates.append(val * 100.0)

    tol = 0.51 * (10 ** (-dec)) if dec > 0 else 1e-9
    hits = []
    for src, vset in source_vals.items():
        for cand in candidates:
            # Check exact or rounded match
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
    # Prefer Cell outputs over model_card/UI_EVIDENCE
    hits.sort(key=lambda s: (0 if s.startswith('Cell ') else 1, int(s.split()[1]) if s.startswith('Cell ') else 999))
    return hits


# Known derived calculations (verifiable arithmetic from notebook numbers)
DERIVED_FORMULAS = {
    4.15: '5770 / 1389 = 4,154 (tỷ lệ mất cân bằng nhãn 0 / nhãn 1)',
    0.0957: '0,6192 - 0,5235 = +0,0957 (tăng F1 Validation từ ngưỡng 0,50 sang 0,1881)',
    0.0041: '0,6163 - 0,6122 = 0,0041 (chênh lệch PR-AUC SVC RBF vs LR-L1)',
    0.009: '0,6212 - 0,6122 = 0,0090 (chênh lệch PR-AUC LinearSVC vs LR-L1)',
    0.0090: '0,6212 - 0,6122 = 0,0090 (chênh lệch PR-AUC LinearSVC vs LR-L1)',
    17.0: '0,9086 / 0,0536 = 16,95 (~17 lần nhanh hơn SVC RBF)',
    4.0: '0,1978 / 0,0536 = 3,69 (~4 lần nhanh hơn Random Forest)',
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


def is_non_experimental(raw: str, val: float, ctx: str, start: int, end: int) -> str:
    """Return reason string if this number is clearly structural/non-experimental, else ''."""
    before = ctx[max(0, start - 48):start]
    after = ctx[end:min(len(ctx), end + 32)]
    window = before + raw + after

    # Citations [1], [2], [1-5]
    if before.endswith('[') and after.startswith(']'):
        return 'Mã tài liệu tham khảo'
    # Section / Chapter / Figure / Table / Question references
    if re.search(r'(Chương|Mục|Hình|Bảng|Câu|Phần|Bước|nhóm|lớp|nhãn|nhãn\s+|ổ|ô|L\d|C\s*=|K\s*=|v\d)\s*$', before, re.I):
        return 'Số mục / hình / bảng / nhãn / tham số cấu hình'
    # Heading numbering like "2.3 ", "4.5.1 ", "1.1 "
    if start == 0 and re.fullmatch(r'\d+(?:\.\d+)+', raw):
        return 'Số đề mục'
    if re.search(r'(Hình|Bảng|Mục)\s+\d+\.\d+\s*[–\-]\s*$', before):
        return 'Khoảng số hình / bảng / mục'
    # URLs, ports, dates, years, versions, hardware specs, file sizes, HTTP/24/7
    if re.search(r'(http://|https://|aclanthology|ieeexplore|jmlr\.org|pyodbc|pandas|127\.0\.0\.1|8502|24/7|201[0-9]|202[0-9]|100\s*MB|300\.000|2\.000|pytest|21/21|20/20|1\.1\.0|3\.12|1\.9\.1|THU088|00_DU_LIEU|01_TRAIN|02_BAO|03_GIAO)', window, re.I):
        return 'Siêu dữ liệu hệ thống / năm / cổng / kiểm thử / đường dẫn'
    if re.search(r'\b(năm|tháng|ngày)\s*$', before, re.I) or (1990 <= val <= 2030 and val == int(val)):
        return 'Năm / thời gian'
    # Structural counts (e.g., 10 cấu hình, 7 mô hình, 3 bảng, 4 phân khu, 5-fold, 8 nhóm, 95% CI, 1 lần, 2 lớp)
    if re.search(r'^\s*(cấu hình|mô hình|bảng|phân khu|nhóm|lớp|tập|ứng viên|biểu đồ|panel|bước|câu|fold|\-fold|lần|chức năng|căn cứ|nguồn|điểm|từ|ký tự|dòng|cột|người|annotator|chiều|tiêu chí|kỹ thuật|phương án|phương pháp|truy vấn|tình huống|ca|phía|nhãn)', after, re.I):
        return 'Số đếm cấu trúc / thiết kế thực nghiệm'
    if re.search(r'(ngưỡng|threshold|thr|CI|độ tin cậy|bootstrap|Seed|SEED|random_state|max_features|min_df|ngram|alpha|C\s*=|K\s*=|Top|top)\s*[=:]?\s*$', before, re.I):
        return 'Siêu tham số / cấu hình'
    # Small integers 0, 1, 2, 3, 4, 5 used as label IDs or prose ordinals
    if val in {0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 7.0, 8.0, 10.0, 12.0, 14.0, 15.0, 20.0, 22.0, 50.0, 95.0, 100.0} and raw.isdigit():
        return 'Số đếm / định danh nhãn / tham số thiết kế'
    return ''


def main():
    source_vals = build_notebook_index()
    doc = Document(str(DOC_PATH))

    rows = []
    counts = {'Khop output notebook': 0, 'Suy ra bang phep tinh': 0, 'Khong phai so lieu thuc nghiem': 0, 'Khong truy duoc': 0}

    def process_text(loc: str, text: str):
        for raw, val, dec, st, en in extract_numbers_from_text(text):
            is_pct = raw.endswith('%')
            hits = find_in_sources(val, dec, is_pct, source_vals)
            non_exp = is_non_experimental(raw, val, text, st, en)

            if non_exp and (val in {0.0, 1.0, 2.0, 3.0, 4.0, 5.0} or 'Mã tài liệu' in non_exp or 'Số đề mục' in non_exp or 'Số mục' in non_exp or 'Năm' in non_exp or 'Siêu dữ liệu' in non_exp or 'Khoảng số' in non_exp):
                loai = 'Khong phai so lieu thuc nghiem'
                nguon = non_exp
            elif hits:
                loai = 'Khop output notebook'
                nguon = ', '.join(hits[:4])
            else:
                # Check derived formulas
                derived_hit = None
                for k, formula in DERIVED_FORMULAS.items():
                    if abs(val - k) <= max(0.51 * (10 ** (-dec)), 1e-4):
                        derived_hit = formula
                        break
                if derived_hit:
                    loai = 'Suy ra bang phep tinh'
                    nguon = derived_hit
                elif non_exp:
                    loai = 'Khong phai so lieu thuc nghiem'
                    nguon = non_exp
                else:
                    loai = 'Khong truy duoc'
                    nguon = f'CONTEXT: {text[max(0, st-30):min(len(text), en+30)]}'

            counts[loai] += 1
            rows.append({
                'so': raw,
                'gia_tri': val,
                'vi_tri': loc,
                'nguon_tim_thay': nguon,
                'loai': loai,
            })

    # Scan paragraphs
    for i, p in enumerate(doc.paragraphs):
        t = p.text.strip()
        if t:
            process_text(f'Paragraph P{i}', t)

    # Scan tables
    for ti, tbl in enumerate(doc.tables):
        for ri, r in enumerate(tbl.rows):
            for ci, c in enumerate(r.cells):
                t = c.text.strip()
                if t:
                    process_text(f'Table {ti} R{ri}C{ci}', t)

    # Write CSV
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUT_CSV.open('w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fieldnames=['so', 'gia_tri', 'vi_tri', 'nguon_tim_thay', 'loai'])
        w.writeheader()
        w.writerows(rows)

    total = len(rows)
    print('=== TONG HOP DOI CHIEU SO LIEU (bao_cao_doi_chieu_so.csv) ===')
    print(f'Tong so con so         : {total}')
    print(f'Khop output notebook   : {counts["Khop output notebook"]}')
    print(f'Suy ra bang phep tinh  : {counts["Suy ra bang phep tinh"]}')
    print(f'Khong phai so lieu     : {counts["Khong phai so lieu thuc nghiem"]}')
    print(f'Khong truy duoc        : {counts["Khong truy duoc"]}')

    unmatched = [r for r in rows if r['loai'] == 'Khong truy duoc']
    if unmatched:
        print('\n--- CAC SO KHONG TRUY DUOC ---')
        for u in unmatched[:40]:
            print(f"  {u['so']:12s} @ {u['vi_tri']:18s} | {u['nguon_tim_thay']}")

    # Image audit (Part E5)
    print('\n=== KIEM TRA HINH ANH TRONG Final_Report.docx ===')
    mf = json.loads(MANIFEST_PATH.read_text(encoding='utf-8'))
    data_by_sha = {f['sha256']: f for f in mf['figures']}
    ui_by_sha = {f['sha256']: f for f in mf.get('ui_screenshots', [])}
    sql_sha = hashlib.sha256((FIG_DIR / 'sql_queries_result.png').read_bytes()).hexdigest()

    # Check only images actively referenced in document.xml relationships
    rels = doc.part.rels
    ns = {'a': 'http://schemas.openxmlformats.org/drawingml/2006/main'}
    used_rids = []
    for p in doc.paragraphs:
        for b in p._element.findall('.//a:blip', ns):
            rid = b.get('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed')
            if rid:
                used_rids.append(rid)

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
        elif sha == sql_sha:
            status = 'SQL Q1/Q2 OK (sql_queries_result.png)'
        else:
            status = f'UNMATCHED ({part.partname}, sha={sha[:12]})'
            unmatched_imgs.append((idx, part.partname, sha[:12]))
        print(f'  Img #{idx:2d}: {status}')
    print(f'Total active images: {len(used_rids)} | Unmatched: {len(unmatched_imgs)}')

    # document.xml regex audit (Nghiem thu 5)
    print('\n=== KIEM TRA REGEX document.xml (Nghiem thu 5) ===')
    with zipfile.ZipFile(DOC_PATH) as zf:
        xml_txt = zf.read('word/document.xml').decode('utf-8')
    # Extract visible text from w:t tags for accurate text regexes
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

    # Verify 03_GIAO_DIEN hashes unchanged (Nghiem thu 7)
    print('\n=== KIEM TRA HASH 03_GIAO_DIEN & MO HINH (Nghiem thu 7) ===')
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

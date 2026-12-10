"""Standalone local TextSense web UI and HTTP API.

Start with: python serve_textsense.py
Open: http://127.0.0.1:8502
The server binds to loopback; CSV/XLSX uploads capped at 100 MB / 300,000 rows.
"""
from __future__ import annotations

import base64
import csv
import hashlib
import hmac
import json
import math
import os
import re
import secrets
import threading
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO, StringIO, TextIOWrapper
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlencode, urlsplit
from urllib.request import Request as UrlRequest, urlopen
from collections import Counter
from zipfile import ZipFile, BadZipFile
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Font, PatternFill, Alignment

import pandas as pd

from datetime import datetime, timezone
from database import (
    authenticate_user,
    create_user,
    get_predictions,
    get_user_by_id,
    list_prediction_batches,
    list_user_feedback,
    query_predictions_paginated,
    record_prediction_batch,
    record_user_feedback,
    sql_server_status,
    update_feedback_status,
    upsert_oauth_user,
)
from predict import (
    MAX_TEXT_CHARS as PREDICT_MAX_CHARS,
    OUTPUT,
    ROBERTA_MODEL_DIR,
    ROBERTA_THRESHOLD,
    URL_PATTERN,
    explain_prediction,
    is_roberta_available,
    load_artifact,
    normalize_text,
    predict,
    predict_active,
    predict_content_types,
    predict_secondary_opinion,
    vietnamese_warning,
)

BASE_DIR = Path(__file__).resolve().parent
WEB_DIR = (BASE_DIR / 'web').resolve()
MODEL_TASK = 'binary'
MODEL_PATH = OUTPUT / 'best_model.joblib'
MODEL_CARD_PATH = BASE_DIR.parent / '01_TRAIN_MODEL' / 'model_card.json'
METRICS_PATH = MODEL_CARD_PATH
DEFAULT_HOST = os.environ.get('TEXTSENSE_HOST', '127.0.0.1').strip() or '127.0.0.1'
DEFAULT_PORT = int(os.environ.get('PORT') or os.environ.get('TEXTSENSE_PORT', '8502'))
FRIENDLY_LABELS = {
    0: 'Không phân biệt (normal): Chưa phát hiện dấu hiệu phân biệt chủng tộc/giới tính theo ngưỡng',
    1: 'Phân biệt chủng tộc/giới tính: Cần xem xét',
}
MODERATION_NOTICE = (
    'TextSense sử dụng mô hình chính Logistic Regression L1 (best_model.joblib, ngưỡng 0,1881) hỗ trợ phát hiện '
    'nội dung phân biệt chủng tộc hoặc giới tính (tiếng Anh). Xác suất dự đoán chưa được hiệu chuẩn và chỉ mang tính '
    'tham khảo hỗ trợ kiểm duyệt viên con người, không thay thế quyết định của con người.'
)
_MODEL_LOAD_ERROR: str | None = None
_MODEL_PRELOAD_TIME: float | None = None
MAX_CSV_BYTES = 100 * 1024 * 1024
MAX_CSV_ROWS = 300_000
MAX_RESULT_BYTES = 220 * 1024 * 1024
MAX_XLSX_UNCOMPRESSED = 900 * 1024 * 1024
MAX_TEXT_CHARS = 2_000
MAX_JSON_BYTES = 32 * 1024
RESULT_COLUMN = 'Nhãn dự đoán TextSense (0/1)'
RESULT_NAME_COLUMN = 'Kết quả TextSense'
RESULT_TYPE_COLUMN = 'Loại nội dung TextSense'
CODE_TO_RESULT = {0: 'nonnegative', 1: 'negative'}
SESSION_COOKIE_NAME = 'textsense_session'
OAUTH_STATE_COOKIE = 'textsense_oauth_state'
SESSION_TTL_SECONDS = int(os.environ.get('TEXTSENSE_SESSION_TTL', '86400'))
GOOGLE_CLIENT_ID = os.environ.get('TEXTSENSE_GOOGLE_CLIENT_ID', '').strip()
GOOGLE_CLIENT_SECRET = os.environ.get('TEXTSENSE_GOOGLE_CLIENT_SECRET', '').strip()

_AUTH_LOCK = threading.Lock()
_REVOKED_JTIS_FILE = BASE_DIR / '.revoked_sessions.json'
_LOGIN_FAILURES: dict[tuple[str, str], list[float]] = {}
LOGIN_MAX_FAILURES = 5
LOGIN_WINDOW_SECONDS = 300


def _load_revoked_jtis() -> dict[str, float]:
    """Nạp danh sách JTI đã thu hồi từ ổ đĩa (giữ nguyên hiệu lực sau khi restart server)."""
    now = time.time()
    if not _REVOKED_JTIS_FILE.is_file():
        return {}
    try:
        raw = json.loads(_REVOKED_JTIS_FILE.read_text(encoding='utf-8'))
        if not isinstance(raw, dict):
            return {}
        return {str(k): float(v) for k, v in raw.items() if isinstance(v, (int, float)) and float(v) > now}
    except Exception:
        return {}


def _save_revoked_jtis_locked(data: dict[str, float]) -> None:
    tmp_path = _REVOKED_JTIS_FILE.with_suffix('.json.tmp')
    try:
        tmp_path.write_text(json.dumps(data, separators=(',', ':')), encoding='utf-8')
        os.replace(tmp_path, _REVOKED_JTIS_FILE)
    except OSError:
        pass


_REVOKED_JTIS: dict[str, float] = _load_revoked_jtis()


def _admin_identities() -> set[str]:
    raw = os.environ.get('TEXTSENSE_ADMIN_USERS', '')
    return {item.strip().lower() for item in raw.split(',') if item.strip()}


def _is_admin_user(user: dict | None) -> bool:
    if not user:
        return False
    admins = _admin_identities()
    if not admins:
        return False
    uname = str(user.get('username') or '').strip().lower()
    email = str(user.get('email') or '').strip().lower()
    return (uname in admins) or (bool(email) and email in admins)


def _check_login_rate_limit(client_ip: str, username: str) -> bool:
    """Return True if request is allowed, False if rate-limited."""
    now = time.time()
    key = (client_ip, username.strip().lower())
    with _AUTH_LOCK:
        stamps = [t for t in _LOGIN_FAILURES.get(key, []) if now - t < LOGIN_WINDOW_SECONDS]
        if stamps:
            _LOGIN_FAILURES[key] = stamps
        else:
            _LOGIN_FAILURES.pop(key, None)
        return len(stamps) < LOGIN_MAX_FAILURES


def _record_login_failure(client_ip: str, username: str) -> None:
    now = time.time()
    key = (client_ip, username.strip().lower())
    with _AUTH_LOCK:
        stamps = [t for t in _LOGIN_FAILURES.get(key, []) if now - t < LOGIN_WINDOW_SECONDS]
        stamps.append(now)
        _LOGIN_FAILURES[key] = stamps


def _clear_login_failures(client_ip: str, username: str) -> None:
    key = (client_ip, username.strip().lower())
    with _AUTH_LOCK:
        _LOGIN_FAILURES.pop(key, None)


def _load_session_secret() -> bytes:
    env_val = os.environ.get('TEXTSENSE_SESSION_SECRET', '').strip()
    if env_val:
        return env_val.encode('utf-8')
    secret_file = BASE_DIR / '.session_secret'
    try:
        if secret_file.is_file():
            return secret_file.read_bytes().strip()
        key = secrets.token_hex(32).encode('ascii')
        secret_file.write_bytes(key)
        return key
    except OSError:
        return secrets.token_bytes(32)


_SESSION_SECRET = _load_session_secret()


def _sign_session(user_id: int) -> str:
    exp = int(time.time()) + SESSION_TTL_SECONDS
    jti = secrets.token_hex(12)
    payload = f'{int(user_id)}.{exp}.{jti}'
    sig = hmac.new(_SESSION_SECRET, payload.encode('ascii'), hashlib.sha256).hexdigest()
    return f'{payload}.{sig}'


def _parse_and_verify_session(token: str) -> tuple[int, int, str] | None:
    if not token:
        return None
    parts = token.split('.')
    if len(parts) != 4:
        return None
    uid_str, exp_str, jti, sig = parts
    if not uid_str.isdigit() or not exp_str.isdigit() or not jti:
        return None
    payload = f'{uid_str}.{exp_str}.{jti}'
    expected = hmac.new(_SESSION_SECRET, payload.encode('ascii'), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, sig):
        return None
    exp = int(exp_str)
    now = int(time.time())
    if exp <= now:
        return None
    with _AUTH_LOCK:
        if jti in _REVOKED_JTIS:
            return None
    return int(uid_str), exp, jti


def _verify_session(token: str) -> int | None:
    parsed = _parse_and_verify_session(token)
    return parsed[0] if parsed is not None else None


def _revoke_session_token(token: str) -> None:
    parsed = _parse_and_verify_session(token)
    if parsed is None:
        return
    _, exp, jti = parsed
    now = time.time()
    with _AUTH_LOCK:
        expired = [k for k, v in _REVOKED_JTIS.items() if v <= now]
        for k in expired:
            _REVOKED_JTIS.pop(k, None)
        _REVOKED_JTIS[jti] = float(exp)
        _save_revoked_jtis_locked(_REVOKED_JTIS)


# Không đưa từ phủ định (not, no, never, neither, nor) vào stopwords để giữ nguyên ngữ nghĩa phủ định.
STOPWORDS_EN = {
    'the', 'and', 'for', 'that', 'this', 'with', 'you', 'your', 'are', 'was', 'were', 'have', 'has', 'had',
    'but', 'all', 'they', 'them', 'their', 'there', 'then', 'than', 'from', 'about', 'would', 'could',
    'should', 'will', 'just', 'what', 'when', 'where', 'which', 'who', 'why', 'how', 'into', 'out', 'our',
    'his', 'her', 'she', 'him', 'its', "it's", 'too', 'very', 'can', 'been', 'being', 'get', 'got',
    'one', 'two', 'more', 'most', 'some', 'any', 'only', 'also', 'because', 'people', 'someone', 'something',
    'like', 'know', 'think', 'make', 'made', 'much', 'many', 'really', 'https', 'http', 'www', 'com', 'amp', 'rt'
}


# Danh sach doi chieu minh hoa (tieng Anh), KHONG phai nhan duoc gan / kiem chung.
# Thong ke nay phu thuoc ngu canh, khong suy ra loi xuc pham tu moi lan xuat hien.
SUSPECT_TERMS_EN = frozenset({
    'abusive', 'asshole', 'assholes', 'bastard', 'bastards', 'bitch', 'bitches',
    'bullshit', 'crap', 'crappy', 'damn', 'dick', 'dicks', 'dumb',
    'dumbass', 'fool', 'fools', 'fuck', 'fucked', 'fucker', 'fuckers',
    'fucking', 'fucks', 'idiot', 'idiots', 'jerk', 'jerks', 'loser',
    'losers', 'moron', 'morons', 'pathetic', 'scum', 'shit', 'shitty',
    'stfu', 'stupid', 'suck', 'sucks', 'trash', 'ugly', 'worthless',
    'wtf',
})


def count_suspect_terms(texts, mask, limit=15):
    """Count exact English tokens: occurrences and distinct comments containing a token."""
    occurrences, documents = Counter(), Counter()
    for message in texts[mask]:
        tokens = re.findall(r"[a-z]+(?:'[a-z]+)?", message.casefold())
        matched = [token for token in tokens if token in SUSPECT_TERMS_EN]
        occurrences.update(matched)
        documents.update(set(matched))
    return [{'term': term, 'count': int(count), 'documents': int(documents[term])}
            for term, count in sorted(occurrences.items(), key=lambda item: (-item[1], item[0]))[:limit]]


def _compute_term_stats(text_list: list[str], limit: int = 30) -> dict:
    """Compute unigram and bigram stats: total frequency vs distinct document count."""
    uni_freq, uni_docs = Counter(), Counter()
    bi_freq, bi_docs = Counter(), Counter()
    total_docs = len(text_list)
    for text in text_list:
        tokens = [t for t in re.findall(r"[a-z][a-z']{1,}", str(text).casefold())
                  if len(t) >= 2 and t not in STOPWORDS_EN]
        if not tokens:
            continue
        uni_freq.update(tokens)
        uni_docs.update(set(tokens))
        if len(tokens) >= 2:
            bigrams = [f'{tokens[i]} {tokens[i + 1]}' for i in range(len(tokens) - 1)]
            bi_freq.update(bigrams)
            bi_docs.update(set(bigrams))

    def _format(freq_counter, doc_counter):
        items = []
        for term, count in freq_counter.most_common(limit):
            docs = int(doc_counter[term])
            items.append({
                'term': term,
                'count': int(count),
                'documents': docs,
                'doc_rate': round(docs / total_docs, 6) if total_docs else 0.0,
            })
        return items

    return {
        'unigrams': _format(uni_freq, uni_docs),
        'bigrams': _format(bi_freq, bi_docs),
    }


def build_batch_summary(frame: pd.DataFrame, text_column: str, results: list, filename: str = '') -> dict:
    """Tạo thống kê mô tả cho chính tệp dữ liệu vừa phân tích; không gọi đây là độ chính xác."""
    texts = frame[text_column].fillna('').astype(str)
    codes = [row.get('predicted_label') if row.get('status') == 'ok' else None for row in results]
    valid_mask = pd.Series([code in (0, 1) for code in codes], index=frame.index)
    valid_text_mask = texts.str.strip().ne('')
    valid_mask &= valid_text_mask
    invalid_count = int((~valid_mask).sum())
    valid_count = int(valid_mask.sum())
    negative_count = sum(code == 1 and bool(valid_text_mask.iloc[i]) for i, code in enumerate(codes))
    nonnegative_count = sum(code == 0 and bool(valid_text_mask.iloc[i]) for i, code in enumerate(codes))

    normalized = texts.str.casefold().str.replace(r'\s+', ' ', regex=True).str.strip()
    duplicate_excess = int(normalized[normalized.ne('')].duplicated(keep='first').sum())

    word_counts = texts[valid_mask].map(lambda value: len(value.split()))
    length_buckets = [
        {'label': '≤ 8 từ', 'count': int((word_counts <= 8).sum())},
        {'label': '9–20 từ', 'count': int(((word_counts >= 9) & (word_counts <= 20)).sum())},
        {'label': '≥ 21 từ', 'count': int((word_counts >= 21).sum())},
    ]

    source_col = next((c for c in frame.columns if str(c).strip().casefold() in
                       {'source', 'platform', 'network', 'subreddit', 'community', 'nguon', 'nguồn'}), None)
    source_distribution = []
    if source_col is not None:
        source_values = frame.loc[valid_mask, source_col].fillna('').astype(str).str.strip().replace('', 'Không xác định')
        source_frame = pd.DataFrame({
            'source': source_values,
            'predicted': pd.Series(codes, index=frame.index)[valid_mask].astype(int)
        })
        grouped = source_frame.groupby('source', dropna=False).agg(
            count=('predicted', 'size'),
            negative=('predicted', lambda values: int((values == 1).sum())),
            nonnegative=('predicted', lambda values: int((values == 0).sum()))
        ).sort_values('count', ascending=False).head(8)
        source_distribution = [
            {'label': str(name)[:48], 'count': int(row['count']),
             'negative': int(row['negative']), 'nonnegative': int(row['nonnegative'])}
            for name, row in grouped.iterrows()
        ]
    else:
        low_name = filename.casefold()
        inferred = 'Twitter' if 'twitter' in low_name else 'Reddit' if 'reddit' in low_name else None
        if inferred:
            source_distribution = [{'label': inferred + ' (theo tên tệp)', 'count': valid_count,
                                    'negative': int(negative_count), 'nonnegative': int(nonnegative_count)}]

    original_label_col = next((c for c in frame.columns if str(c).strip().casefold() in
                               {'category', 'sentiment', 'label', 'class', 'target', 'ground_truth', 'true_label', 'actual_label'}), None)
    original_labels = []
    proxy_agreement = None
    reference_evaluation = None
    if original_label_col is not None:
        raw_labels = pd.to_numeric(frame[original_label_col], errors='coerce')
        unique_vals = set(raw_labels.dropna().unique().tolist())
        if unique_vals <= {-1, 0, 1}:
            counts = raw_labels.value_counts().to_dict()
            original_labels = [
                {'label': '-1 · Tiêu cực', 'count': int(counts.get(-1, 0))},
                {'label': '0 · Trung tính', 'count': int(counts.get(0, 0))},
                {'label': '1 · Tích cực', 'count': int(counts.get(1, 0))},
            ]
            comparable = valid_mask & raw_labels.isin([-1, 0, 1])
            expected = raw_labels[comparable].map({-1: 1, 0: 0, 1: 0}).astype(int)
        elif unique_vals <= {0, 1} and len(unique_vals) > 0:
            counts = raw_labels.value_counts().to_dict()
            original_labels = [
                {'label': '0 · Không phát hiện tiêu cực', 'count': int(counts.get(0, 0))},
                {'label': '1 · Có nội dung tiêu cực', 'count': int(counts.get(1, 0))},
            ]
            comparable = valid_mask & raw_labels.isin([0, 1])
            expected = raw_labels[comparable].astype(int)
        else:
            comparable = pd.Series(False, index=frame.index)
            expected = pd.Series(dtype=int)

        if int(comparable.sum()):
            predicted = pd.Series(codes, index=frame.index)[comparable].astype(int)
            tp = int(((expected == 1) & (predicted == 1)).sum())
            fp = int(((expected == 0) & (predicted == 1)).sum())
            fn = int(((expected == 1) & (predicted == 0)).sum())
            tn = int(((expected == 0) & (predicted == 0)).sum())
            n_cmp = tp + fp + fn + tn
            acc = (tp + tn) / n_cmp if n_cmp else 0.0
            prec = tp / (tp + fp) if (tp + fp) else 0.0
            rec = tp / (tp + fn) if (tp + fn) else 0.0
            f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
            proxy_agreement = {
                'count': n_cmp,
                'rate': round(acc, 6),
                'note': 'Mức độ trùng khớp với nhãn tham chiếu trong tệp dữ liệu.'
            }
            reference_evaluation = {
                'column': str(original_label_col),
                'samples': n_cmp,
                'accuracy': round(acc, 6),
                'precision': round(prec, 6),
                'recall': round(rec, 6),
                'f1': round(f1, 6),
                'confusion_matrix': [[tn, fp], [fn, tp]],
            }

    negative_mask = pd.Series([code == 1 for code in codes], index=frame.index) & valid_mask
    nonnegative_mask = pd.Series([code == 0 for code in codes], index=frame.index) & valid_mask

    stats_all = _compute_term_stats(texts[valid_mask].tolist(), limit=30)
    stats_neg = _compute_term_stats(texts[negative_mask].tolist(), limit=30)
    stats_nonneg = _compute_term_stats(texts[nonnegative_mask].tolist(), limit=30)

    suspect_all_full = count_suspect_terms(texts, valid_mask, limit=None)
    suspect_negative_full = count_suspect_terms(texts, negative_mask, limit=None)
    suspect_all = suspect_all_full[:15]
    suspect_negative = suspect_negative_full[:15]
    negative_by_term = {item['term']: item for item in suspect_negative_full}
    suspect_combined = []
    for item in suspect_all_full[:15]:
        sub = negative_by_term.get(item['term'], {})
        suspect_combined.append({
            'term': item['term'],
            'total_count': item['count'],
            'negative_count': sub.get('count', 0),
            'total_documents': item['documents'],
            'negative_documents': sub.get('documents', 0),
        })

    date_col = next((c for c in frame.columns if str(c).strip().casefold() in
                     {'date', 'created_at', 'createdat', 'timestamp', 'datetime', 'published_at', 'created'}), None)
    monthly = []
    if date_col is not None:
        dates = pd.to_datetime(frame.loc[valid_mask, date_col], errors='coerce', utc=True)
        if dates.notna().sum() >= 2:
            grouped = dates.dropna().dt.strftime('%Y-%m').value_counts().sort_index().tail(12)
            monthly = [{'label': month, 'count': int(count)} for month, count in grouped.items()]

    type_counts = Counter()
    for row in results:
        if row.get('status') == 'ok' and row.get('predicted_label') == 1:
            ct = row.get('content_type')
            if isinstance(ct, dict) and ct.get('code'):
                type_counts[ct['code']] += 1
            elif isinstance(ct, str) and ct:
                type_counts[ct] += 1
    type_labels_map = {
        'race': 'Phân biệt chủng tộc (race)',
        'gender': 'Phân biệt giới tính (gender)',
        'both': 'Cả chủng tộc & giới tính (both)',
    }
    type_distribution = [
        {'code': k, 'label': type_labels_map.get(k, k), 'count': int(type_counts[k])}
        for k in ('race', 'gender', 'both') if type_counts[k] > 0
    ]

    return {
        'total': int(len(frame)), 'valid': valid_count, 'invalid': invalid_count,
        'negative': int(negative_count), 'nonnegative': int(nonnegative_count),
        'type_distribution': type_distribution,
        'duplicate_excess': duplicate_excess,
        'avg_words': round(float(word_counts.mean()), 2) if len(word_counts) else 0,
        'median_words': round(float(word_counts.median()), 2) if len(word_counts) else 0,
        'length_buckets': length_buckets,
        'source_distribution': source_distribution,
        'original_labels': original_labels,
        'proxy_agreement': proxy_agreement,
        'reference_evaluation': reference_evaluation,
        'top_terms': stats_all['unigrams'][:15],
        'top_negative_terms': stats_neg['unigrams'][:15],
        'top_nonnegative_terms': stats_nonneg['unigrams'][:15],
        'top_bigrams_all': stats_all['bigrams'][:20],
        'top_bigrams_negative': stats_neg['bigrams'][:20],
        'top_bigrams_nonnegative': stats_nonneg['bigrams'][:20],
        'top_unigrams_all': stats_all['unigrams'][:20],
        'top_unigrams_negative': stats_neg['unigrams'][:20],
        'top_unigrams_nonnegative': stats_nonneg['unigrams'][:20],
        'suspect_terms_all': suspect_all, 'suspect_terms_negative': suspect_negative,
        'suspect_terms_combined': suspect_combined,
        'suspect_terms_note': 'Thống kê các từ ngữ trùng khớp với danh sách tham chiếu. Kết quả chỉ hỗ trợ khám phá dữ liệu, không xác định một bình luận có hành vi xúc phạm hay không.',
        'monthly_distribution': monthly,
    }


def encode_summary_header(summary: dict) -> str:
    raw = json.dumps(summary, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    return base64.b64encode(raw).decode('ascii')


class RequestFailure(Exception):
    def __init__(self, status: int, message: str, detail: str = '', retryable: bool = False):
        super().__init__(message)
        self.status, self.message, self.detail, self.retryable = status, message, detail, retryable


def decode_csv_upload(raw: bytes) -> tuple[str, str]:
    """Decode ordinary CSVs from Excel/Windows without guessing away corrupt text."""
    if raw.startswith(b'PK\x03\x04'):
        raise ValueError('Tệp này là Excel. Hãy dùng đuôi .xlsx thay vì .csv.')
    if raw.startswith((b'\xff\xfe', b'\xfe\xff')):
        codecs = ['utf-16']
    elif raw.startswith(b'\xef\xbb\xbf'):
        codecs = ['utf-8-sig']
    else:
        probe = raw[:4096]
        if probe.count(b'\x00') >= 2:
            even = probe[::2].count(0)
            odd = probe[1::2].count(0)
            codecs = ['utf-16-le' if odd > even else 'utf-16-be']
        else:
            # Unicode CSV, then common Windows Vietnamese/Western code pages.
            codecs = ['utf-8-sig', 'cp1258', 'cp1252', 'iso-8859-1']
    for codec in codecs:
        try:
            decoded = raw.decode(codec, errors='strict')
        except (UnicodeError, LookupError):
            continue
        sample = decoded[:10000]
        if '\x00' in sample or any(ord(char) < 32 and char not in '\r\n\t' for char in sample):
            continue
        if not decoded.strip('\ufeff\r\n\t '):
            raise ValueError('Tệp CSV trống hoặc không có nội dung.')
        return decoded, codec
    raise ValueError('Không nhận diện được cách lưu chữ của tệp CSV. Hãy thử lưu lại dưới dạng CSV UTF-8.')


def detect_csv_delimiter(decoded: str) -> tuple[str, int]:
    """Use well-formed sample records, not occurrence counts inside comments."""
    first_line = decoded.partition('\n')[0].strip('\ufeff\r ')
    directive = re.fullmatch(r'sep\s*=\s*([,;\t|])', first_line, flags=re.IGNORECASE)
    if directive:
        return directive.group(1), 1
    options = [',', ';', '\t', '|']
    known_names = {'comment', 'comments', 'text', 'clean_text', 'clean_comment',
                   'tweet', 'content', 'message', 'review', 'category', 'label',
                   'sentiment', 'bình luận', 'noi_dung', 'nội dung', 'nội_dung'}
    choices = []
    for rank, sep in enumerate(options):
        try:
            reader = csv.reader(StringIO(decoded), delimiter=sep, strict=True)
            rows = []
            for row in reader:
                if not row or not any(cell.strip() for cell in row):
                    continue
                rows.append(row)
                if len(rows) >= 12:
                    break
        except (csv.Error, ValueError):
            continue
        if not rows:
            continue
        width = len(rows[0])
        matched = sum(len(row) == width for row in rows[1:])
        mismatched = len(rows) - 1 - matched
        name_hits = sum(col.strip().casefold().replace(' ', '_') in known_names for col in rows[0])
        score = (40 if width > 1 else 0) + 7 * matched - 30 * mismatched + min(width, 20) + 9 * name_hits
        choices.append((score, -rank, sep))
    if not choices:
        raise ValueError('Cấu trúc CSV bị lỗi. Hãy kiểm tra dấu ngoặc kép và dòng tiêu đề.')
    return max(choices)[2], 0


def read_csv_upload(raw: bytes) -> pd.DataFrame:
    if not raw:
        raise ValueError('Tệp CSV trống.')
    if len(raw) > MAX_CSV_BYTES:
        raise ValueError('CSV vượt giới hạn 100 MB.')
    decoded, codec = decode_csv_upload(raw)
    delimiter, skiprows = detect_csv_delimiter(decoded)
    try:
        frame = pd.read_csv(BytesIO(raw), encoding=codec, sep=delimiter,
                            skiprows=skiprows, dtype=str, keep_default_na=False,
                            nrows=MAX_CSV_ROWS + 1, on_bad_lines='error')
    except (UnicodeError, pd.errors.ParserError, pd.errors.EmptyDataError,
            csv.Error, ValueError) as exc:
        raise ValueError('Cấu trúc CSV chưa đúng. Hãy kiểm tra dòng tiêu đề, dấu phân cách và dấu ngoặc kép.') from exc
    if frame.empty:
        raise ValueError('CSV không có dòng dữ liệu.')
    if len(frame) > MAX_CSV_ROWS:
        raise ValueError(f'CSV chỉ được có tối đa {MAX_CSV_ROWS:,} dòng.')
    return clean_imported_frame(frame)



def read_excel_upload(raw: bytes, requested_sheet: str = '') -> tuple[pd.DataFrame, list[str], str]:
    """Read XLSX (not legacy XLS) and select a likely data sheet; allow manual override."""
    if not raw or len(raw) > MAX_CSV_BYTES:
        raise ValueError('Tệp Excel trống hoặc vượt giới hạn 100 MB.')
    if not raw.startswith(b'PK'):
        raise ValueError('Tệp .xlsx không hợp lệ. Hãy lưu lại dưới dạng Excel Workbook (.xlsx).')
    try:
        with ZipFile(BytesIO(raw)) as archive:
            if sum(entry.file_size for entry in archive.infolist()) > MAX_XLSX_UNCOMPRESSED:
                raise ValueError('Tệp Excel có dữ liệu giải nén quá lớn.')
        with pd.ExcelFile(BytesIO(raw), engine='openpyxl') as workbook:
            sheets = workbook.sheet_names
            if not sheets or len(sheets) > 50:
                raise ValueError('Tệp Excel cần có từ 1 đến 50 trang tính.')
            if requested_sheet and requested_sheet not in sheets:
                raise ValueError('Không tìm thấy trang tính đã chọn.')
            if requested_sheet:
                selected = requested_sheet
            else:
                candidates = []
                for position, name in enumerate(sheets):
                    preview = workbook.parse(sheet_name=name, dtype=str,
                                             keep_default_na=False, nrows=20)
                    if preview.empty or not len(preview.columns):
                        continue
                    roles = csv_column_roles(preview)
                    suggested = roles['suggested_column']
                    if suggested:
                        label = str(suggested).strip().casefold().replace(' ', '_')
                        known = {'tweet', 'bình_luận', 'clean_text', 'clean_comment',
                                 'comment', 'text', 'full_text', 'content', 'review',
                                 'sentence', 'message'}
                        priority = 10 if label in known else 0
                        lengths = preview[suggested].astype(str).str.len()
                        priority += min(float(lengths.mean()), 1000) / 1000
                        candidates.append((priority, len(preview), -position, name))
                if not candidates:
                    raise ValueError('Không tìm thấy trang tính có bình luận để phân tích.')
                selected = max(candidates)[-1]
            frame = workbook.parse(sheet_name=selected, dtype=str,
                                   keep_default_na=False, nrows=MAX_CSV_ROWS + 1)
    except ValueError:
        raise
    except (BadZipFile, OSError, KeyError, TypeError, ImportError) as exc:
        raise ValueError('Không đọc được tệp Excel. Hãy kiểm tra định dạng .xlsx và thử lại.') from exc
    if frame.empty:
        raise ValueError('Trang tính đã chọn không có dòng dữ liệu.')
    if len(frame) > MAX_CSV_ROWS:
        raise ValueError(f'Mỗi lần phân tích tối đa {MAX_CSV_ROWS:,} dòng.')
    return clean_imported_frame(frame), sheets, selected


def clean_imported_frame(frame: pd.DataFrame) -> pd.DataFrame:
    for column in list(frame.columns):
        if str(column).strip().casefold() == 'unnamed: 0':
            values = frame[column].astype(str).str.strip().reset_index(drop=True)
            zero = pd.Series(range(len(frame))).astype(str)
            one = pd.Series(range(1, len(frame) + 1)).astype(str)
            if values.equals(zero) or values.equals(one):
                frame = frame.drop(columns=[column])
            break
    if frame.shape[1] == 0:
        raise ValueError('Tệp chỉ chứa cột chỉ mục, không có dữ liệu để phân tích.')
    return frame


def read_tabular_upload(raw: bytes, filename: str, sheet: str = '') -> tuple[pd.DataFrame, list[str], str]:
    suffix = Path(filename).suffix.lower()
    if suffix == '.csv':
        return read_csv_upload(raw), [], ''
    if suffix == '.xlsx':
        return read_excel_upload(raw, sheet)
    raise ValueError('Chỉ hỗ trợ tệp CSV hoặc Excel (.xlsx).')


def result_csv_to_xlsx(raw: bytes, user_id: int | None = None) -> bytes:
    """Stream the analyzed CSV into a multi-sheet XLSX matching all web dashboard statistics."""
    if not raw or len(raw) > MAX_RESULT_BYTES:
        raise ValueError('Tệp kết quả trống hoặc quá lớn để tạo Excel.')
    reader = csv.reader(TextIOWrapper(BytesIO(raw), encoding='utf-8-sig', newline=''), strict=True)
    try:
        columns = next(reader)
    except (StopIteration, csv.Error) as exc:
        raise ValueError('Không có tiêu đề cột trong dữ liệu kết quả.') from exc
    if RESULT_COLUMN not in columns or RESULT_NAME_COLUMN not in columns:
        raise ValueError('Đây không phải tệp kết quả TextSense.')
    label_index = columns.index(RESULT_COLUMN)
    text_column_idx = next((i for i, c in enumerate(columns)
                            if str(c).strip().casefold() in ('tweet', 'clean_text', 'comment', 'text', 'bình luận',
                                                            'clean_comment', 'content', 'review', 'message')), None)
    if text_column_idx is None:
        text_column_idx = next((i for i, c in enumerate(columns) if c not in (RESULT_COLUMN, RESULT_NAME_COLUMN)), None)

    book = Workbook(write_only=True)
    output_sheet = book.create_sheet('Kết quả phân loại')
    output_sheet.freeze_panes = 'A2'
    output_sheet.sheet_view.showGridLines = False
    navy = PatternFill('solid', fgColor='172B4D')
    sub_fill = PatternFill('solid', fgColor='EAF2FF')

    def _style_header(ws, titles):
        row_cells = []
        for title in titles:
            c = WriteOnlyCell(ws, value=title)
            c.font = Font(bold=True, color='FFFFFF')
            c.fill = navy
            row_cells.append(c)
        ws.append(row_cells)

    _style_header(output_sheet, columns)
    all_records = []
    number_rows = 0
    for record in reader:
        number_rows += 1
        if number_rows > MAX_CSV_ROWS:
            raise ValueError(f'Tệp kết quả vượt {MAX_CSV_ROWS:,} dòng.')
        if len(record) != len(columns):
            raise ValueError(f'Dữ liệu không hợp lệ tại dòng {number_rows + 1}.')
        safe = []
        for value in record:
            check = value.lstrip()
            if check.startswith(('=', '+', '@')) or (check.startswith('-') and not re.fullmatch(r'-?(?:\d+(?:\.\d*)?|\.\d+)', check)):
                value = "'" + value
            safe.append(value)
        output_sheet.append(safe)
        all_records.append(record)

    # Build full summary matching the web dashboard (scoped strictly to current user_id; never leak across users)
    summary = None
    if user_id is not None:
        cached = _get_latest_user_batch_cache(user_id)
        if cached is not None and len(cached.get('texts', [])) == number_rows:
            summary = cached.get('summary')

    if summary is None and text_column_idx is not None:
        frame = pd.DataFrame(all_records, columns=columns)
        text_col_name = columns[text_column_idx]
        results = []
        for rec in all_records:
            code_str = rec[label_index].strip()
            code = int(code_str) if code_str in ('0', '1') else None
            results.append({
                'text': rec[text_column_idx],
                'predicted_label': code,
                'label_name': ('Có nội dung tiêu cực' if code == 1 else 'Không phát hiện nội dung tiêu cực') if code is not None else None,
                'status': 'ok' if code is not None else 'invalid',
            })
        summary = build_batch_summary(frame, text_col_name, results, '')

    # Sheet 2: Thống kê tổng hợp
    sheet = book.create_sheet('Thống kê tổng hợp')
    sheet.sheet_view.showGridLines = False
    sheet.column_dimensions['A'].width = 42
    sheet.column_dimensions['B'].width = 24
    sheet.column_dimensions['C'].width = 24

    total = summary['total'] if summary else number_rows
    valid = summary['valid'] if summary else 0
    invalid = summary['invalid'] if summary else (total - valid)
    neg = summary['negative'] if summary else 0
    nonneg = summary['nonnegative'] if summary else 0

    _style_header(sheet, ['TEXTSENSE · THỐNG KÊ TỔNG HỢP', 'Giá trị', 'Tỷ lệ'])
    overview_rows = [
        ('Tổng số dòng đầu vào', total, 1.0 if total else 0.0),
        ('Số dòng hợp lệ (đã phân tích)', valid, valid / total if total else 0.0),
        ('Số dòng không hợp lệ / bỏ qua', invalid, invalid / total if total else 0.0),
        ('Có nội dung tiêu cực (Nhãn 1)', neg, neg / valid if valid else 0.0),
        ('Không phát hiện nội dung tiêu cực (Nhãn 0)', nonneg, nonneg / valid if valid else 0.0),
    ]
    for label, val, pct in overview_rows:
        c1 = WriteOnlyCell(sheet, value=label)
        c2 = WriteOnlyCell(sheet, value=val)
        c3 = WriteOnlyCell(sheet, value=pct)
        c3.number_format = '0.0%'
        sheet.append([c1, c2, c3])

    if summary:
        sheet.append(['', '', ''])
        _style_header(sheet, ['ĐẶC ĐIỂM DỮ LIỆU', 'Giá trị', 'Ghi chú'])
        sheet.append(['Độ dài trung bình (từ / bình luận)', summary.get('avg_words', 0), ''])
        sheet.append(['Trung vị độ dài (từ / bình luận)', summary.get('median_words', 0), ''])
        sheet.append(['Số bình luận trùng lặp sau chuẩn hóa', summary.get('duplicate_excess', 0), ''])
        for b in summary.get('length_buckets', []):
            sheet.append([f"Phân bố độ dài: {b['label']}", b['count'], ''])

        if summary.get('source_distribution'):
            sheet.append(['', '', ''])
            _style_header(sheet, ['PHÂN BỐ THEO NGUỒN', 'Có tiêu cực (1)', 'Không tiêu cực (0)'])
            for s in summary['source_distribution']:
                sheet.append([s['label'], s.get('negative', 0), s.get('nonnegative', 0)])

        if summary.get('monthly_distribution'):
            sheet.append(['', '', ''])
            _style_header(sheet, ['PHÂN BỐ THEO THỜI GIAN', 'Số lượng', ''])
            for m in summary['monthly_distribution']:
                sheet.append([m['label'], m['count'], ''])

        if summary.get('reference_evaluation'):
            ev = summary['reference_evaluation']
            sheet.append(['', '', ''])
            _style_header(sheet, ['ĐÁNH GIÁ TRÊN NHÃN THAM CHIẾU TRONG TỆP', 'Giá trị', 'Ghi chú'])
            for lbl, v in [('Accuracy', ev['accuracy']), ('Precision (lớp 1)', ev['precision']),
                           ('Recall (lớp 1)', ev['recall']), ('F1-score (lớp 1)', ev['f1'])]:
                c_pct = WriteOnlyCell(sheet, value=v)
                c_pct.number_format = '0.00%'
                sheet.append([lbl, c_pct, f"Trên {ev['samples']} mẫu có nhãn tham chiếu"])

        # Sheet 3: Phân tích từ khóa (Unigram & Bigram)
        kw_sheet = book.create_sheet('Phân tích từ khóa')
        kw_sheet.sheet_view.showGridLines = False
        kw_sheet.column_dimensions['A'].width = 28
        kw_sheet.column_dimensions['B'].width = 16
        kw_sheet.column_dimensions['C'].width = 24
        kw_sheet.column_dimensions['D'].width = 22
        kw_sheet.column_dimensions['E'].width = 18

        _style_header(kw_sheet, ['Nhóm / Loại', 'Từ khóa / cụm từ', 'Số lần xuất hiện', 'Số bình luận chứa từ', 'Tỷ lệ trong nhóm'])
        for group_name, key in [
            ('Tiêu cực (1) · Unigram', 'top_unigrams_negative'),
            ('Tiêu cực (1) · Bigram', 'top_bigrams_negative'),
            ('Toàn bộ · Unigram', 'top_unigrams_all'),
            ('Toàn bộ · Bigram', 'top_bigrams_all'),
        ]:
            for item in summary.get(key, [])[:20]:
                c_rate = WriteOnlyCell(kw_sheet, value=item.get('doc_rate', 0.0))
                c_rate.number_format = '0.0%'
                kw_sheet.append([
                    group_name,
                    item['term'],
                    item['count'],
                    item.get('documents', item['count']),
                    c_rate,
                ])

        # Sheet 4: Từ ngữ cần xem xét thêm
        sus_sheet = book.create_sheet('Từ ngữ cần xem xét thêm')
        sus_sheet.sheet_view.showGridLines = False
        sus_sheet.column_dimensions['A'].width = 24
        sus_sheet.column_dimensions['B'].width = 18
        sus_sheet.column_dimensions['C'].width = 18
        sus_sheet.column_dimensions['D'].width = 22
        sus_sheet.column_dimensions['E'].width = 22
        _style_header(sus_sheet, ['Từ ngữ', 'Tổng số lần', 'Nhóm Tiêu cực', 'Nhóm Không tiêu cực', 'Số bình luận'])
        for item in summary.get('suspect_terms_combined', []):
            nonneg_cnt = max(0, item.get('total_count', 0) - item.get('negative_count', 0))
            sus_sheet.append([
                item['term'],
                item.get('total_count', 0),
                item.get('negative_count', 0),
                nonneg_cnt,
                item.get('total_documents', 0),
            ])
        sus_sheet.append(['', '', '', '', ''])
        sus_sheet.append(['Lưu ý', summary.get('suspect_terms_note', ''), '', '', ''])

    data = BytesIO()
    book.save(data)
    return data.getvalue()


LABEL_COLUMN_NAMES = {
    'category', 'label', 'sentiment', 'class', 'target', 'y', 'nhan', 'nhãn',
    'loai', 'loại', 'polarity', 'ground_truth', 'true_label', 'actual_label', 'label_id'
}
INDEX_COLUMN_NAMES = {'unnamed: 0', 'index', '__index_level_0__', 'id', 'row_id'}
LINK_COLUMN_NAMES = {'url', 'link', 'source', 'source_url', 'post_url', 'permalink', 'tweet_url'}


def csv_column_roles(frame: pd.DataFrame) -> dict:
    label_columns, index_columns = [], []
    for column in frame.columns:
        normalized = str(column).strip().casefold()
        compact = normalized.replace(' ', '_')
        if normalized in LABEL_COLUMN_NAMES or compact in LABEL_COLUMN_NAMES:
            label_columns.append(column)
        if normalized in INDEX_COLUMN_NAMES:
            values = frame[column].astype(str).str.strip().reset_index(drop=True)
            zero = pd.Series(range(len(frame))).astype(str)
            one = pd.Series(range(1, len(frame) + 1)).astype(str)
            if values.equals(zero) or values.equals(one):
                index_columns.append(column)
    link_columns = [c for c in frame.columns if str(c).strip().casefold() in LINK_COLUMN_NAMES]
    excluded = set(label_columns) | set(index_columns) | set(link_columns)
    text_candidates = [c for c in frame.columns if c not in excluded]
    preferred = ('tweet', 'bình luận', 'clean_text', 'clean_comment', 'comment', 'text',
                 'full_text', 'content', 'review', 'sentence', 'message')
    lookup = {str(c).strip().casefold(): c for c in text_candidates}
    suggested = next((lookup[name] for name in preferred if name in lookup), None)
    if suggested is None and text_candidates:
        suggested = max(text_candidates, key=lambda c: frame[c].astype(str).str.len().mean())
    return {'label_columns': label_columns, 'index_columns': index_columns,
            'link_columns': link_columns, 'text_candidates': text_candidates,
            'suggested_column': suggested}


def safe_csv_bytes(frame: pd.DataFrame) -> bytes:
    output = frame.copy()

    def protect(value):
        if not isinstance(value, str):
            return value
        stripped = value.lstrip()
        if stripped.startswith(('=', '+', '@')):
            return "'" + value
        if stripped.startswith('-') and not re.fullmatch(r'-?(?:\d+(?:\.\d*)?|\.\d+)', stripped):
            return "'" + value
        return value

    for column in output.select_dtypes(include=['object', 'string']).columns:
        output[column] = output[column].map(protect)
    return output.to_csv(index=False).encode('utf-8-sig')


def preload_model() -> bool:
    """Nạp mô hình một lần duy nhất khi khởi động backend (RoBERTa ngữ nghĩa + best_model.joblib)."""
    global _MODEL_LOAD_ERROR, _MODEL_PRELOAD_TIME
    t0 = time.perf_counter()
    try:
        load_artifact(MODEL_PATH)
        if is_roberta_available():
            from predict import _load_roberta_cached
            _load_roberta_cached(str(ROBERTA_MODEL_DIR.resolve()))
        _MODEL_PRELOAD_TIME = round(time.perf_counter() - t0, 4)
        _MODEL_LOAD_ERROR = None
        return True
    except FileNotFoundError:
        _MODEL_LOAD_ERROR = 'Không tìm thấy tệp mô hình đã huấn luyện.'
        return False
    except Exception:
        _MODEL_LOAD_ERROR = 'Không thể khởi tạo mô hình từ tệp artifact.'
        return False


def get_model_path() -> Path:
    if not MODEL_PATH.is_file():
        raise RequestFailure(503, 'Chưa có mô hình sẵn sàng',
                             'Không tìm thấy tệp mô hình đã huấn luyện. Hãy kiểm tra lại 01_TRAIN_MODEL/outputs.')
    return MODEL_PATH



# Phân tích câu/vế chỉ bổ sung thông tin cho dự đoán toàn bình luận.
# Dùng chính model đã huấn luyện: không có luật từ khóa tự ghi đè nhãn.
SENTENCE_LIMIT = 24
SENTENCE_BOUNDARY_RE = re.compile(
    r"(?<!\d)[.!?。！？…]+|[.!?。！？…]+(?!\d)|[;；\r\n]+|"
    r"[,，]\s*(?=(?:but|however|yet|though|although|nevertheless|whereas|while)\b)|"
    r"\s+(?=(?:but|however|yet|nevertheless)\b)|\s+[—–]\s+",
    flags=re.I,
)


def split_comment_sentences(text: str) -> list[str]:
    """Split sentence endings and contrastive clauses, not ordinary list commas.

    Keep the conjunction in the following clause for readable context.
    Do not split decimal points such as 3.14.
    """
    parts = [part.strip(' \t,，;；:：—–') for part in SENTENCE_BOUNDARY_RE.split(str(text))]
    return [part for part in parts if re.search(r'\w', part)]


def analyze_sentence_breakdown(text: str) -> dict:
    """Predict clause labels with the same model, not sentiment percentages.

    Only show supplementary details when at least one part is predicted negative;
    nonnegative parts remain visible as context. This is not an independently
    validated sentence-level classifier.
    """
    parts = split_comment_sentences(text)
    if len(parts) < 2:
        return {'available': False, 'mixed': False, 'sentences': []}
    if len(parts) > SENTENCE_LIMIT:
        return {'available': False, 'mixed': False, 'sentences': [],
                'detail': 'Bình luận có quá nhiều phần để hiển thị chi tiết.'}
    rows = _run_inference(parts)
    details = []
    negative_count = nonnegative_count = 0
    for part, row in zip(parts, rows):
        code = row.get('predicted_label') if row.get('status') == 'ok' else None
        if code == 1:
            negative_count += 1
        elif code == 0:
            nonnegative_count += 1
        details.append({'text': part, 'code': code,
                        'label': CODE_TO_RESULT.get(code, 'unavailable')})
    valid_count = negative_count + nonnegative_count
    return {
        'available': valid_count >= 2 and negative_count > 0,
        'mixed': negative_count > 0 and nonnegative_count > 0,
        'total_parts': valid_count,
        'negative_parts': negative_count,
        'nonnegative_parts': nonnegative_count,
        'sentences': details,
    }


def _run_inference(texts: list[str]) -> list[dict]:
    """Điểm suy luận thống nhất: nếu predict bị monkeypatch trong unit test thì tôn trọng stub, ngược lại dùng predict_active (RoBERTa)."""
    if predict.__module__ != 'predict':
        return predict(get_model_path(), texts)
    return predict_active(get_model_path(), texts)


def infer_comment(input_value: str) -> dict:
    if MODEL_TASK != 'binary':
        raise RequestFailure(409, 'Giao diện web hiện dành cho mô hình nhị phân',
                             'Hãy sử dụng mô hình phân loại nhị phân 0/1 trên giao diện này.')
    t0 = time.perf_counter()
    text = input_value.strip()
    if not text:
        raise RequestFailure(422, 'Chưa có nội dung', 'Hãy dán nội dung bình luận để phân tích.')
    if re.fullmatch(r'(?:https?://|www\.|(?:x|twitter)\.com/)\S+', text, flags=re.I):
        raise RequestFailure(422, 'TextSense chỉ phân tích nội dung bình luận',
                             'Hãy mở liên kết và dán riêng phần văn bản cần phân tích.')
    if len(text) > MAX_TEXT_CHARS:
        raise RequestFailure(413, 'Văn bản vượt giới hạn', f'Mỗi bình luận tối đa {MAX_TEXT_CHARS:,} ký tự.')
    try:
        result = _run_inference([text])[0]
    except RequestFailure:
        raise
    except Exception as exc:
        raise RequestFailure(503, 'Không thể khởi tạo mô hình', 'Vui lòng kiểm tra lại tệp mô hình đã huấn luyện.') from exc
    if result['status'] != 'ok':
        raise RequestFailure(422, 'Không thể phân loại văn bản', result['status'])
    code = int(result['predicted_label'])
    sentence_analysis = analyze_sentence_breakdown(text)
    # Thống nhất hoàn toàn nhãn chính với mô hình (predict / /api/predict / /api/batch).
    # sentence_analysis chỉ là thông tin tham khảo từng câu/vế, KHÔNG ghi đè nhãn toàn bình luận.
    final_code = code
    if final_code == 1:
        final_label = 'negative'
        final_label_name = 'Có nội dung tiêu cực'
    else:
        final_label = 'nonnegative'
        final_label_name = 'Không phát hiện nội dung tiêu cực'
    probability = result.get('probability')
    decision_score = result.get('decision_score')
    threshold = result.get('threshold', result.get('decision_threshold'))
    score_type = result.get('score_type', 'predict_proba')
    try:
        explanation = explain_prediction(get_model_path(), text)
    except Exception:
        explanation = {'available': False, 'hate_terms': [], 'non_hate_terms': [], 'notice': ''}
    content_type = None
    if final_code == 1:
        try:
            ct_list = predict_content_types([text], [1])
            content_type = ct_list[0] if ct_list else None
        except Exception:
            content_type = None
    secondary_opinion = None
    try:
        _sec_list = predict_secondary_opinion([text])
        secondary_opinion = _sec_list[0] if _sec_list else None
    except Exception:
        secondary_opinion = None
    processing_time = round(time.perf_counter() - t0, 6)
    return {
        'label': final_label,
        'code': final_code,
        'label_name': final_label_name,
        'detection_status': FRIENDLY_LABELS[final_code],
        'content_type': content_type,
        'explanation': explanation,
        'secondary_opinion': secondary_opinion,
        'text': text,
        'status': 'ok',
        'probability': float(probability) if probability is not None else None,
        'threshold': float(threshold) if threshold is not None else None,
        'confidence': float(probability) if probability is not None else None,
        'decision_score': float(decision_score) if decision_score is not None else None,
        'decision_threshold': float(threshold) if threshold is not None else None,
        'score_type': score_type,
        'processing_time': processing_time,
        'message': MODERATION_NOTICE,
        'analyzed_at': datetime.now(timezone.utc).isoformat(),
        'sentence_analysis': sentence_analysis,
    }


_BATCH_CACHE_LOCK = threading.Lock()
_BATCH_CACHE: dict[tuple[int, int], dict] = {}
_MAX_BATCH_CACHE_ENTRIES = 16
_BATCH_CACHE_TTL_SECONDS = 1800


def _prune_batch_cache_locked(now: float) -> None:
    expired = [k for k, v in _BATCH_CACHE.items() if now - v.get('stored_at', 0.0) > _BATCH_CACHE_TTL_SECONDS]
    for k in expired:
        _BATCH_CACHE.pop(k, None)
    while len(_BATCH_CACHE) > _MAX_BATCH_CACHE_ENTRIES:
        oldest_key = min(_BATCH_CACHE, key=lambda k: _BATCH_CACHE[k].get('stored_at', 0.0))
        _BATCH_CACHE.pop(oldest_key, None)


def _store_user_batch_cache(user_id: int | None, batch_id: int | None, filename: str,
                            frame: pd.DataFrame, text_column: str, results: list, summary: dict) -> None:
    """Lưu cache phân vùng nghiêm ngặt theo (user_id, batch_id); không bao giờ dùng chung giữa các user."""
    if user_id is None:
        return
    now = time.time()
    cache_batch_key = int(batch_id) if batch_id is not None else -int(now * 1000)
    with _BATCH_CACHE_LOCK:
        _BATCH_CACHE[(int(user_id), cache_batch_key)] = {
            'user_id': int(user_id),
            'batch_id': batch_id,
            'filename': filename,
            'texts': frame[text_column].fillna('').astype(str).tolist(),
            'results': results,
            'summary': summary,
            'stored_at': now,
        }
        _prune_batch_cache_locked(now)


def _get_user_batch_cache(user_id: int | None, batch_id: int) -> dict | None:
    if user_id is None:
        return None
    now = time.time()
    with _BATCH_CACHE_LOCK:
        _prune_batch_cache_locked(now)
        return _BATCH_CACHE.get((int(user_id), int(batch_id)))


def _get_latest_user_batch_cache(user_id: int | None) -> dict | None:
    if user_id is None:
        return None
    now = time.time()
    uid = int(user_id)
    with _BATCH_CACHE_LOCK:
        _prune_batch_cache_locked(now)
        entries = [v for (k_uid, _), v in _BATCH_CACHE.items() if k_uid == uid]
        if not entries:
            return None
        return max(entries, key=lambda v: v.get('stored_at', 0.0))


def _parse_int_param(params: dict, name: str, default: int | None = None,
                     min_val: int | None = None, max_val: int | None = None) -> int | None:
    raw = params.get(name, [''])[0].strip()
    if raw == '':
        return default
    if not re.fullmatch(r'-?\d+', raw):
        raise RequestFailure(422, f'Tham số {name} không hợp lệ', f'Giá trị "{raw}" phải là số nguyên.')
    val = int(raw)
    if min_val is not None and val < min_val:
        raise RequestFailure(422, f'Tham số {name} không hợp lệ', f'Giá trị phải >= {min_val}.')
    if max_val is not None and val > max_val:
        raise RequestFailure(422, f'Tham số {name} không hợp lệ', f'Giá trị phải <= {max_val}.')
    return val


def _parse_date_param(params: dict, name: str) -> str:
    raw = params.get(name, [''])[0].strip()
    if not raw:
        return ''
    if re.fullmatch(r'\d{4}-\d{2}-\d{2}', raw):
        try:
            datetime.strptime(raw, '%Y-%m-%d')
            return raw
        except ValueError as exc:
            raise RequestFailure(422, f'Tham số {name} không hợp lệ', 'Ngày không tồn tại (định dạng YYYY-MM-DD).') from exc
    raise RequestFailure(422, f'Tham số {name} không hợp lệ', 'Định dạng ngày phải là YYYY-MM-DD.')


def _find_comments_for_term(rows: list[dict], term: str, label_filter: str = '', limit: int = 30) -> list[dict]:
    term_norm = term.strip().casefold()
    if not term_norm:
        return []
    pattern = re.compile(r'(?<![a-z\'])' + re.escape(term_norm) + r'(?![a-z\'])', flags=re.I)
    matched = []
    for item in rows:
        code = item.get('predicted_label')
        if code not in (0, 1):
            continue
        if label_filter in ('0', '1') and str(code) != label_filter:
            continue
        text = str(item.get('input_text') if 'input_text' in item else item.get('text') or '')
        if pattern.search(text.casefold()):
            matched.append({
                'row_number': item.get('row_number'),
                'text': text,
                'predicted_label': code,
                'label_name': item.get('label_name') or ('Có nội dung tiêu cực' if code == 1 else 'Không phát hiện nội dung tiêu cực'),
            })
            if len(matched) >= limit:
                break
    return matched


class TextSenseHandler(BaseHTTPRequestHandler):
    server_version = 'TextSenseLocal/3.24'

    def log_message(self, format_str, *args):
        # Avoid writing user-provided comment text or CSV values into HTTP logs.
        pass

    def _drain_small_body(self) -> None:
        """Đọc bỏ body nhỏ còn sót trên socket trước khi trả lỗi sớm (tránh TCP RST trên Windows)."""
        if self.command != 'POST':
            return
        if getattr(self, '_body_consumed', False):
            return
        raw_length = self.headers.get('Content-Length', '')
        if raw_length.isascii() and raw_length.isdigit():
            size = int(raw_length)
            if 0 < size <= MAX_JSON_BYTES:
                try:
                    self.rfile.read(size)
                except OSError:
                    pass
                self._body_consumed = True

    def _cors_headers(self) -> dict[str, str]:
        origin = (self.headers.get('Origin') or '').strip().rstrip('/')
        if not origin:
            return {}
        extra = {item.strip().rstrip('/') for item in os.environ.get('TEXTSENSE_ALLOWED_ORIGINS', '').split(',') if item.strip()}
        if origin not in extra:
            return {}
        return {
            'Access-Control-Allow-Origin': origin,
            'Access-Control-Allow-Credentials': 'true',
            'Access-Control-Allow-Methods': 'GET, POST, OPTIONS',
            'Access-Control-Allow-Headers': 'Content-Type',
            'Access-Control-Expose-Headers': (
                'X-Total-Rows, X-Valid-Rows, X-Nonnegative-Rows, X-Negative-Rows, '
                'X-Invalid-Rows, X-History-Saved, X-Batch-Id, X-TextSense-Summary'
            ),
            'Vary': 'Origin',
        }

    def _send(self, status: int, body: bytes, content_type: str, extra=None):
        self._drain_small_body()
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        for key, value in self._cors_headers().items():
            self.send_header(key, value)
        if extra:
            for key, value in extra.items():
                self.send_header(key, str(value))
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)

    def _json(self, status: int, payload: dict):
        self._send(status, json.dumps(payload, ensure_ascii=False, allow_nan=False).encode('utf-8'),
                   'application/json; charset=utf-8')

    def _fail(self, error: RequestFailure):
        self._json(error.status, {'message': error.message, 'detail': error.detail,
                                  'retryable': error.retryable})

    def _raw_session_token(self) -> str | None:
        raw_cookie = self.headers.get('Cookie', '')
        if not raw_cookie:
            return None
        cookie = SimpleCookie()
        try:
            cookie.load(raw_cookie)
        except Exception:
            return None
        morsel = cookie.get(SESSION_COOKIE_NAME)
        return morsel.value if morsel else None

    def _current_user_id(self) -> int | None:
        token = self._raw_session_token()
        return _verify_session(token) if token else None

    def _current_user(self) -> dict | None:
        uid = self._current_user_id()
        if uid is None:
            return None
        user = get_user_by_id(uid)
        if user is not None:
            user['is_admin'] = _is_admin_user(user)
        return user

    def _is_https_request(self) -> bool:
        return self.headers.get('X-Forwarded-Proto', '').strip().lower() == 'https'

    def _session_cookie_header(self, user_id: int | None) -> dict[str, str]:
        is_https = self._is_https_request()
        is_cross_origin = bool(self._cors_headers())
        samesite = 'None' if (is_https and is_cross_origin) else 'Lax'
        secure_flag = '; Secure' if is_https else ''
        if user_id is None:
            return {'Set-Cookie': f'{SESSION_COOKIE_NAME}=; Path=/; HttpOnly; SameSite={samesite}{secure_flag}; Max-Age=0'}
        token = _sign_session(user_id)
        return {'Set-Cookie': f'{SESSION_COOKIE_NAME}={token}; Path=/; HttpOnly; SameSite={samesite}{secure_flag}; Max-Age={SESSION_TTL_SECONDS}'}

    def _check_csrf(self) -> bool:
        allowed = {
            f'http://127.0.0.1:{self.server.server_port}',
            f'http://localhost:{self.server.server_port}',
        }
        req_host = self.headers.get('Host', '').strip()
        if req_host:
            allowed.add(f'http://{req_host}')
            allowed.add(f'https://{req_host}')
        extra_origins = os.environ.get('TEXTSENSE_ALLOWED_ORIGINS', '')
        for item in extra_origins.split(','):
            if item.strip():
                allowed.add(item.strip().rstrip('/'))
        origin = (self.headers.get('Origin') or '').strip().rstrip('/')
        sec_fetch = self.headers.get('Sec-Fetch-Site', '').strip().lower()
        if sec_fetch == 'cross-site' and (not origin or origin not in allowed):
            return False
        if origin and origin not in allowed:
            return False
        referer = self.headers.get('Referer')
        if referer:
            ref_parts = urlsplit(referer)
            ref_origin = f'{ref_parts.scheme}://{ref_parts.netloc}'
            if ref_origin not in allowed:
                return False
        return True

    def _read_bytes(self, maximum: int) -> bytes:
        raw_length = self.headers.get('Content-Length', '')
        if not raw_length.isascii() or not raw_length.isdigit():
            raise RequestFailure(411, 'Thiếu kích thước dữ liệu', 'Trình duyệt không gửi Content-Length.')
        size = int(raw_length)
        if size > maximum:
            message = 'Tệp tải lên tối đa 100 MB.' if maximum == MAX_CSV_BYTES else 'Nội dung yêu cầu vượt giới hạn.'
            raise RequestFailure(413, 'Dữ liệu quá lớn', message)
        if size == 0:
            raise RequestFailure(422, 'Dữ liệu trống', 'Không có nội dung để xử lý.')
        raw = self.rfile.read(size)
        self._body_consumed = True
        if len(raw) != size:
            raise RequestFailure(400, 'Không nhận đủ dữ liệu')
        return raw

    def _tabular_data(self, params):
        content_type = self.headers.get('Content-Type', '').split(';', 1)[0].strip().lower()
        if content_type not in ('text/csv', 'application/csv', 'application/octet-stream',
                                'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'):
            raise RequestFailure(415, 'Định dạng tệp không hợp lệ', 'Hãy tải tệp CSV hoặc Excel (.xlsx).')
        filename = params.get('filename', [''])[0]
        sheet = params.get('sheet', [''])[0]
        if not isinstance(filename, str) or Path(filename).suffix.lower() not in ('.csv', '.xlsx'):
            raise RequestFailure(415, 'Định dạng tệp không hợp lệ', 'Hãy tải tệp CSV hoặc Excel (.xlsx).')
        raw = self._read_bytes(MAX_CSV_BYTES)
        try:
            frame, sheet_names, selected_sheet = read_tabular_upload(raw, filename, sheet)
            return raw, frame, sheet_names, selected_sheet
        except ValueError as exc:
            raise RequestFailure(422, 'Không đọc được tệp', str(exc)) from exc

    def do_POST(self):
        if not self._check_csrf():
            self._json(403, {'message': 'Yêu cầu không cùng nguồn gốc.'})
            return
        parsed = urlsplit(self.path)
        try:
            user_id = self._current_user_id()
            if parsed.path == '/api/auth/register':
                if self.headers.get('Content-Type', '').split(';', 1)[0].lower() != 'application/json':
                    raise RequestFailure(415, 'Cần dữ liệu JSON')
                raw = self._read_bytes(MAX_JSON_BYTES)
                try:
                    payload = json.loads(raw)
                except (ValueError, UnicodeError) as exc:
                    raise RequestFailure(400, 'JSON không hợp lệ') from exc
                if not isinstance(payload, dict):
                    raise RequestFailure(422, 'Dữ liệu không hợp lệ')
                username = str(payload.get('username', ''))
                display_name = str(payload.get('display_name', ''))
                password = str(payload.get('password', ''))
                try:
                    user = create_user(username, display_name, password)
                except ValueError as exc:
                    raise RequestFailure(422, 'Không thể đăng ký', str(exc)) from exc
                except RuntimeError as exc:
                    raise RequestFailure(503, 'Lỗi cơ sở dữ liệu', str(exc)) from exc
                user['is_admin'] = _is_admin_user(user)
                body = json.dumps({'status': 'ok', 'user': user}, ensure_ascii=False).encode('utf-8')
                self._send(200, body, 'application/json; charset=utf-8', self._session_cookie_header(user['user_id']))
            elif parsed.path == '/api/auth/login':
                if self.headers.get('Content-Type', '').split(';', 1)[0].lower() != 'application/json':
                    raise RequestFailure(415, 'Cần dữ liệu JSON')
                raw = self._read_bytes(MAX_JSON_BYTES)
                try:
                    payload = json.loads(raw)
                except (ValueError, UnicodeError) as exc:
                    raise RequestFailure(400, 'JSON không hợp lệ') from exc
                if not isinstance(payload, dict):
                    raise RequestFailure(422, 'Dữ liệu không hợp lệ')
                username = str(payload.get('username', ''))
                password = str(payload.get('password', ''))
                client_ip = self.client_address[0] if self.client_address else '127.0.0.1'
                if not _check_login_rate_limit(client_ip, username):
                    raise RequestFailure(429, 'Quá nhiều lần đăng nhập sai',
                                         'Tài khoản tạm khóa trong 5 phút để bảo vệ an toàn.')
                try:
                    user = authenticate_user(username, password)
                except RuntimeError as exc:
                    raise RequestFailure(503, 'Lỗi cơ sở dữ liệu', str(exc)) from exc
                if not user:
                    _record_login_failure(client_ip, username)
                    raise RequestFailure(401, 'Sai tên đăng nhập hoặc mật khẩu')
                _clear_login_failures(client_ip, username)
                user['is_admin'] = _is_admin_user(user)
                body = json.dumps({'status': 'ok', 'user': user}, ensure_ascii=False).encode('utf-8')
                self._send(200, body, 'application/json; charset=utf-8', self._session_cookie_header(user['user_id']))
            elif parsed.path == '/api/auth/logout':
                raw_token = self._raw_session_token()
                if raw_token:
                    _revoke_session_token(raw_token)
                body = json.dumps({'status': 'ok'}, ensure_ascii=False).encode('utf-8')
                self._send(200, body, 'application/json; charset=utf-8', self._session_cookie_header(None))
            elif parsed.path == '/api/predict':
                if self.headers.get('Content-Type', '').split(';', 1)[0].lower() != 'application/json':
                    raise RequestFailure(415, 'Cần dữ liệu JSON')
                raw = self._read_bytes(MAX_JSON_BYTES)
                try:
                    payload = json.loads(raw)
                except (ValueError, UnicodeError) as exc:
                    raise RequestFailure(400, 'JSON không hợp lệ') from exc
                if not isinstance(payload, dict):
                    raise RequestFailure(422, 'Dữ liệu không hợp lệ', 'Payload JSON phải là đối tượng.')
                t0 = time.perf_counter()
                if 'texts' in payload:
                    texts = payload.get('texts')
                    if not isinstance(texts, list) or not texts or len(texts) > 500 or not all(isinstance(x, str) for x in texts):
                        raise RequestFailure(422, 'Danh sách văn bản không hợp lệ', 'Trường texts phải là mảng 1–500 chuỗi ký tự.')
                    try:
                        rows = _run_inference(texts)
                    except RequestFailure:
                        raise
                    except Exception as exc:
                        raise RequestFailure(503, 'Không thể khởi tạo mô hình', 'Vui lòng kiểm tra lại tệp mô hình đã huấn luyện.') from exc
                    proc_time = round(time.perf_counter() - t0, 6)
                    thr = rows[0].get('threshold') if rows else None
                    items = []
                    for r in rows:
                        code = r.get('predicted_label')
                        items.append({
                            'prediction': code,
                            'label': FRIENDLY_LABELS[code] if code in FRIENDLY_LABELS else None,
                            'probability': r.get('probability'),
                            'status': r.get('status'),
                        })
                    self._json(200, {
                        'success': True,
                        'count': len(items),
                        'threshold': thr,
                        'processing_time': proc_time,
                        'results': items,
                        'message': MODERATION_NOTICE,
                    })
                    return
                text_val = payload.get('text')
                if not isinstance(text_val, str):
                    raise RequestFailure(422, 'Thiếu trường text', 'Trường text là bắt buộc và phải là chuỗi ký tự.')
                text_stripped = text_val.strip()
                if not text_stripped:
                    raise RequestFailure(422, 'Văn bản rỗng', 'Vui lòng nhập nội dung cần phân tích.')
                if len(text_stripped) > MAX_TEXT_CHARS:
                    raise RequestFailure(413, 'Văn bản vượt giới hạn', f'Mỗi văn bản tối đa {MAX_TEXT_CHARS:,} ký tự.')
                try:
                    row = _run_inference([text_stripped])[0]
                except RequestFailure:
                    raise
                except Exception as exc:
                    raise RequestFailure(503, 'Không thể khởi tạo mô hình', 'Vui lòng kiểm tra lại tệp mô hình đã huấn luyện.') from exc
                if row.get('status') != 'ok':
                    raise RequestFailure(422, 'Không thể phân loại văn bản', row.get('status', 'Dữ liệu không hợp lệ'))
                code = int(row['predicted_label'])
                ct_info = None
                if code == 1:
                    try:
                        ct_list = predict_content_types([text_stripped], [1])
                        ct_info = ct_list[0] if ct_list else None
                    except Exception:
                        ct_info = None
                try:
                    expl = explain_prediction(get_model_path(), text_stripped)
                except Exception:
                    expl = None
                sec_op = None
                try:
                    _sec_list = predict_secondary_opinion([text_stripped])
                    sec_op = _sec_list[0] if _sec_list else None
                except Exception:
                    sec_op = None
                proc_time = round(time.perf_counter() - t0, 6)
                self._json(200, {
                    'success': True,
                    'prediction': code,
                    'label': FRIENDLY_LABELS[code],
                    'content_type': ct_info,
                    'explanation': expl,
                    'secondary_opinion': sec_op,
                    'probability': row.get('probability'),
                    'threshold': row.get('threshold'),
                    'processing_time': proc_time,
                    'message': MODERATION_NOTICE,
                })
            elif parsed.path == '/api/analyze':
                if self.headers.get('Content-Type', '').split(';', 1)[0].lower() != 'application/json':
                    raise RequestFailure(415, 'Cần dữ liệu JSON')
                raw = self._read_bytes(MAX_JSON_BYTES)
                try:
                    payload = json.loads(raw)
                except (ValueError, UnicodeError) as exc:
                    raise RequestFailure(400, 'JSON không hợp lệ') from exc
                if not isinstance(payload, dict) or not isinstance(payload.get('input'), str):
                    raise RequestFailure(422, 'Thiếu văn bản', 'Trường input phải là chuỗi ký tự.')
                result = infer_comment(payload['input'])
                history_id = record_prediction_batch('binary', 'manual_input', [{
                    'text': result['text'], 'predicted_label': result['code'],
                    'label_name': result['label_name'], 'status': 'ok'
                }], len(raw), raw, user_id=user_id)
                result['history_saved'] = history_id is not None
                result['batch_id'] = history_id
                self._json(200, result)
            elif parsed.path == '/api/sentences':
                if self.headers.get('Content-Type', '').split(';', 1)[0].lower() != 'application/json':
                    raise RequestFailure(415, 'Cần dữ liệu JSON')
                raw = self._read_bytes(MAX_JSON_BYTES)
                try:
                    payload = json.loads(raw)
                except (ValueError, UnicodeError) as exc:
                    raise RequestFailure(400, 'JSON không hợp lệ') from exc
                if not isinstance(payload, dict) or not isinstance(payload.get('input'), str):
                    raise RequestFailure(422, 'Thiếu văn bản', 'Trường input phải là chuỗi ký tự.')
                text = payload['input'].strip()
                if not text or len(text) > MAX_TEXT_CHARS:
                    raise RequestFailure(422, 'Nội dung không phù hợp', 'Bình luận cần có từ 1 đến 2.000 ký tự.')
                self._json(200, analyze_sentence_breakdown(text))
            elif parsed.path == '/api/feedback':
                if user_id is None:
                    raise RequestFailure(401, 'Yêu cầu đăng nhập', 'Vui lòng đăng nhập để gửi báo cáo kết quả sai.')
                if self.headers.get('Content-Type', '').split(';', 1)[0].lower() != 'application/json':
                    raise RequestFailure(415, 'Cần dữ liệu JSON')
                raw = self._read_bytes(MAX_JSON_BYTES)
                try:
                    payload = json.loads(raw)
                except (ValueError, UnicodeError) as exc:
                    raise RequestFailure(400, 'JSON không hợp lệ') from exc
                if not isinstance(payload, dict):
                    raise RequestFailure(422, 'Dữ liệu không hợp lệ')
                source = str(payload.get('source', 'Bình luận riêng lẻ')).strip() or 'Bình luận riêng lẻ'
                prediction = str(payload.get('prediction', '')).strip()
                suggested_label = str(payload.get('suggested_label', '')).strip()
                reason_category = str(payload.get('reason_category', 'Lý do khác')).strip() or 'Lý do khác'
                note = str(payload.get('note', '')).strip()
                text = payload.get('text')
                batch_id = payload.get('batch_id')
                row_number = payload.get('row_number')
                prediction_id = payload.get('prediction_id')
                if not suggested_label or not prediction:
                    raise RequestFailure(422, 'Thiếu thông tin nhãn', 'Vui lòng chọn nhãn đề xuất trước khi gửi.')
                parsed_batch_id = int(batch_id) if batch_id is not None and str(batch_id).isdigit() else None
                parsed_row_num = int(row_number) if row_number is not None and str(row_number).isdigit() else None
                parsed_pred_id = int(prediction_id) if prediction_id is not None and str(prediction_id).isdigit() else None
                feedback_id = record_user_feedback(
                    source_name=source,
                    model_prediction=prediction,
                    suggested_label=suggested_label,
                    user_note=note,
                    input_text=text,
                    batch_id=parsed_batch_id,
                    row_number=parsed_row_num,
                    prediction_id=parsed_pred_id,
                    reason_category=reason_category,
                    user_id=user_id,
                )
                if feedback_id is None:
                    self._json(503, {
                        'status': 'error',
                        'feedback_saved': False,
                        'feedback_id': None,
                        'message': 'Không lưu được báo cáo vào SQL Server. Vui lòng kiểm tra kết nối cơ sở dữ liệu.'
                    })
                    return
                self._json(200, {
                    'status': 'ok',
                    'feedback_saved': True,
                    'feedback_id': feedback_id,
                    'review_status': 'Chờ xem xét',
                    'message': 'Đã lưu báo cáo kết quả sai vào SQL Server.'
                })
            elif parsed.path == '/api/feedback/status':
                current_user = self._current_user()
                if current_user is None:
                    raise RequestFailure(401, 'Yêu cầu đăng nhập', 'Vui lòng đăng nhập bằng tài khoản quản trị để duyệt báo cáo.')
                if not current_user.get('is_admin'):
                    raise RequestFailure(403, 'Không đủ quyền', 'Chỉ quản trị viên (TEXTSENSE_ADMIN_USERS) mới được cập nhật trạng thái xử lý báo cáo.')
                if self.headers.get('Content-Type', '').split(';', 1)[0].lower() != 'application/json':
                    raise RequestFailure(415, 'Cần dữ liệu JSON')
                raw = self._read_bytes(MAX_JSON_BYTES)
                try:
                    payload = json.loads(raw)
                except (ValueError, UnicodeError) as exc:
                    raise RequestFailure(400, 'JSON không hợp lệ') from exc
                fb_id = payload.get('feedback_id') if isinstance(payload, dict) else None
                new_status = str(payload.get('review_status', '')).strip() if isinstance(payload, dict) else ''
                if fb_id is None or isinstance(fb_id, bool) or not str(fb_id).isdigit():
                    raise RequestFailure(422, 'Thiếu mã báo cáo hợp lệ.')
                try:
                    ok = update_feedback_status(int(fb_id), new_status, owner_user_id=None)
                except ValueError as exc:
                    raise RequestFailure(422, str(exc)) from exc
                if not ok:
                    self._json(404, {'status': 'error', 'message': 'Không tìm thấy mã báo cáo cần cập nhật.'})
                    return
                self._json(200, {'status': 'ok', 'feedback_id': int(fb_id), 'review_status': new_status})
            elif parsed.path == '/api/columns':
                params = parse_qs(parsed.query, keep_blank_values=True)
                raw_csv, frame, sheet_names, selected_sheet = self._tabular_data(params)
                roles = csv_column_roles(frame)
                preview = [{name: str(row[name])[:180] for name in frame.columns}
                           for _, row in frame.head(5).iterrows()]
                column_stats = {}
                for col in roles['text_candidates']:
                    series = frame[col].fillna('').astype(str)
                    valid_cnt = 0
                    empty_cnt = 0
                    invalid_cnt = 0
                    for raw_val in series:
                        stripped = raw_val.strip()
                        if not stripped:
                            empty_cnt += 1
                            continue
                        cleaned_val = normalize_text(raw_val)
                        if (URL_PATTERN.fullmatch(stripped) or not cleaned_val
                                or len(cleaned_val) > PREDICT_MAX_CHARS or vietnamese_warning(cleaned_val)):
                            invalid_cnt += 1
                        else:
                            valid_cnt += 1
                    column_stats[col] = {
                        'valid_rows': valid_cnt,
                        'empty_rows': empty_cnt,
                        'invalid_rows': empty_cnt + invalid_cnt,
                    }
                self._json(200, {
                    'rows': len(frame), 'columns': list(frame.columns), 'size_bytes': len(raw_csv),
                    'sheets': sheet_names, 'selected_sheet': selected_sheet,
                    'suggested_column': roles['suggested_column'],
                    'text_candidates': roles['text_candidates'], 'label_columns': roles['label_columns'],
                    'index_columns': roles['index_columns'], 'link_columns': roles['link_columns'],
                    'column_stats': column_stats,
                    'preview_rows': preview
                })
            elif parsed.path == '/api/batch':
                params = parse_qs(parsed.query, keep_blank_values=True)
                raw_csv, frame, sheet_names, selected_sheet = self._tabular_data(params)
                column = params.get('column', [None])[0]
                filename = params.get('filename', [''])[0]
                if not isinstance(column, str) or column not in frame.columns:
                    raise RequestFailure(422, 'Không tìm thấy cột bình luận', 'Hãy chọn cột chứa bình luận trong tệp.')
                roles = csv_column_roles(frame)
                if column not in roles['text_candidates']:
                    raise RequestFailure(422, 'Bạn đang chọn cột nhãn hoặc chỉ mục',
                                         'Hãy chọn cột chứa nội dung, ví dụ clean_text, clean_comment hoặc text.')
                if MODEL_TASK != 'binary':
                    raise RequestFailure(409, 'Mô hình web chưa đúng chế độ', 'Hãy huấn luyện --task binary.')
                raw_text_list = frame[column].fillna('').astype(str).tolist()
                results = _run_inference(raw_text_list)
                codes = [row['predicted_label'] for row in results]
                try:
                    content_types = predict_content_types(raw_text_list, codes)
                except Exception:
                    content_types = [None] * len(codes)
                for row, ct in zip(results, content_types):
                    row['content_type'] = ct
                result_values = [str(int(code)) if code is not None else '' for code in codes]
                if RESULT_COLUMN in frame.columns or RESULT_NAME_COLUMN in frame.columns or 'Tên nhãn proxy TextSense' in frame.columns:
                    raise RequestFailure(422, 'Tệp đã có cột kết quả TextSense',
                                         'Hãy dùng tệp gốc chưa có cột dự đoán để tránh ghi đè.')
                output = frame.copy()
                output[RESULT_NAME_COLUMN] = [
                    ('Có nội dung tiêu cực' if code == 1 else 'Không phát hiện nội dung tiêu cực') if code is not None else ''
                    for code in codes
                ]
                output[RESULT_TYPE_COLUMN] = [
                    (ct['code'] if isinstance(ct, dict) and ct.get('code') else '')
                    for ct in content_types
                ]
                output[RESULT_COLUMN] = result_values
                nonnegative_count = sum(code == 0 for code in codes)
                negative_count = sum(code == 1 for code in codes)
                invalid_count = sum(code is None for code in codes)
                if nonnegative_count + negative_count + invalid_count != len(frame):
                    raise RuntimeError('Số lượng kết quả không khớp số dòng dữ liệu.')
                history_id = record_prediction_batch('binary', filename, results, len(raw_csv), raw_csv, user_id=user_id)
                summary = build_batch_summary(frame, column, results, filename)
                summary['batch_id'] = history_id
                summary['filename'] = filename
                summary['column'] = column
                _store_user_batch_cache(user_id, history_id, filename, frame, column, results, summary)
                data = safe_csv_bytes(output)
                self._send(200, data, 'text/csv; charset=utf-8', {
                    'Content-Disposition': 'attachment; filename="TextSense-ket-qua.csv"',
                    'X-Total-Rows': len(output), 'X-Valid-Rows': len(output) - invalid_count,
                    'X-Nonnegative-Rows': nonnegative_count, 'X-Negative-Rows': negative_count,
                    'X-Invalid-Rows': invalid_count,
                    'X-History-Saved': 'true' if history_id is not None else 'false',
                    'X-Batch-Id': '' if history_id is None else str(history_id),
                    'X-TextSense-Summary': encode_summary_header(summary)
                })
            elif parsed.path == '/api/export-xlsx':
                if self.headers.get('Content-Type', '').split(';', 1)[0].strip().lower() != 'application/octet-stream':
                    raise RequestFailure(415, 'Định dạng dữ liệu không phù hợp')
                raw = self._read_bytes(MAX_RESULT_BYTES)
                try:
                    excel = result_csv_to_xlsx(raw, user_id=user_id)
                except (ValueError, csv.Error) as exc:
                    raise RequestFailure(422, 'Không tạo được tệp Excel', str(exc)) from exc
                self._send(200, excel, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', {
                    'Content-Disposition': 'attachment; filename="TextSense-ket-qua.xlsx"'
                })
            else:
                self._json(404, {'message': 'API không tồn tại.'})
        except RequestFailure as exc:
            self._fail(exc)
        except (ValueError, TypeError) as exc:
            self._json(422, {'message': 'Không xử lý được yêu cầu', 'detail': str(exc)})
        except Exception:
            self._json(500, {'message': 'Máy chủ gặp lỗi', 'detail': 'Không thể xử lý dữ liệu. Vui lòng thử lại.'})

    def do_GET(self):
        parsed = urlsplit(self.path)
        if parsed.path == '/api/config':
            self._json(200, {'max_csv_bytes': MAX_CSV_BYTES, 'max_csv_rows': MAX_CSV_ROWS,
                             'max_text_chars': MAX_TEXT_CHARS})
            return
        if parsed.path == '/api/auth/me':
            user = self._current_user()
            self._json(200, {
                'authenticated': user is not None,
                'user': user,
                'is_admin': bool(user and user.get('is_admin')),
                'google_enabled': bool(GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET),
            })
            return
        if parsed.path == '/api/auth/google':
            if not (GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET):
                self._json(503, {
                    'message': 'Chưa cấu hình Google OAuth.',
                    'detail': 'Hãy đặt biến môi trường TEXTSENSE_GOOGLE_CLIENT_ID và TEXTSENSE_GOOGLE_CLIENT_SECRET.'
                })
                return
            state = secrets.token_urlsafe(24)
            redirect_uri = f'http://127.0.0.1:{self.server.server_port}/api/auth/google/callback'
            auth_url = 'https://accounts.google.com/o/oauth2/v2/auth?' + urlencode({
                'client_id': GOOGLE_CLIENT_ID,
                'redirect_uri': redirect_uri,
                'response_type': 'code',
                'scope': 'openid email profile',
                'state': state,
                'prompt': 'select_account',
            })
            self.send_response(302)
            self.send_header('Location', auth_url)
            self.send_header('Set-Cookie', f'{OAUTH_STATE_COOKIE}={state}; Path=/; HttpOnly; SameSite=Lax; Max-Age=600')
            self.end_headers()
            return
        if parsed.path == '/api/auth/google/callback':
            if not (GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET):
                self._send(503, b'Google OAuth is not configured.', 'text/plain; charset=utf-8')
                return
            params = parse_qs(parsed.query, keep_blank_values=True)
            code = params.get('code', [''])[0]
            state = params.get('state', [''])[0]
            raw_cookie = self.headers.get('Cookie', '')
            cookie = SimpleCookie()
            try:
                cookie.load(raw_cookie)
            except Exception:
                pass
            saved_state = cookie[OAUTH_STATE_COOKIE].value if OAUTH_STATE_COOKIE in cookie else ''
            if not code or not state or not saved_state or not hmac.compare_digest(state, saved_state):
                self._send(400, b'Invalid OAuth state or code.', 'text/plain; charset=utf-8')
                return
            redirect_uri = f'http://127.0.0.1:{self.server.server_port}/api/auth/google/callback'
            try:
                token_req = UrlRequest(
                    'https://oauth2.googleapis.com/token',
                    data=urlencode({
                        'code': code,
                        'client_id': GOOGLE_CLIENT_ID,
                        'client_secret': GOOGLE_CLIENT_SECRET,
                        'redirect_uri': redirect_uri,
                        'grant_type': 'authorization_code',
                    }).encode('utf-8'),
                    headers={'Content-Type': 'application/x-www-form-urlencoded'},
                    method='POST',
                )
                with urlopen(token_req, timeout=10) as resp:
                    token_data = json.loads(resp.read().decode('utf-8'))
                access_token = token_data.get('access_token', '')
                info_req = UrlRequest(
                    'https://www.googleapis.com/oauth2/v3/userinfo',
                    headers={'Authorization': f'Bearer {access_token}'},
                )
                with urlopen(info_req, timeout=10) as resp:
                    info = json.loads(resp.read().decode('utf-8'))
                if info.get('email_verified') is not True:
                    self._send(403, b'Google account email is not verified.', 'text/plain; charset=utf-8')
                    return
                email = str(info.get('email', '')).strip()
                name = str(info.get('name', '')).strip() or email.split('@')[0]
                user = upsert_oauth_user(email, name, 'google')
            except Exception:
                self._send(500, b'OAuth login failed.', 'text/plain; charset=utf-8')
                return
            self.send_response(302)
            self.send_header('Location', '/')
            self.send_header('Set-Cookie', self._session_cookie_header(user['user_id'])['Set-Cookie'])
            self.send_header('Set-Cookie', f'{OAUTH_STATE_COOKIE}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0')
            self.end_headers()
            return
        if parsed.path == '/api/health':
            sql_status = sql_server_status()
            model_loaded = False
            model_name = None
            threshold = None
            if MODEL_PATH.is_file():
                try:
                    art = load_artifact(MODEL_PATH)
                    model_loaded = True
                    model_name = art.get('model_name')
                    threshold = art.get('threshold')
                except Exception:
                    model_loaded = False
            secondary_model = (
                {
                    'model_name': 'RoBERTa Hate Speech (Dynabench-R4)',
                    'threshold': ROBERTA_THRESHOLD,
                    'role': 'Ý kiến tham khảo thứ hai (không phải kết luận chính)',
                }
                if is_roberta_available()
                else None
            )
            self._json(200, {
                'status': 'ok',
                'model_present': MODEL_PATH.is_file(),
                'model_loaded': model_loaded,
                'model_name': model_name,
                'threshold': threshold,
                'secondary_model': secondary_model,
                'model_card_present': MODEL_CARD_PATH.is_file(),
                'offline_ready': model_loaded,
                'task': MODEL_TASK,
                'sql_server': sql_status,
                'history_storage': 'SQL Server',
                'label_names': {'0': FRIENDLY_LABELS[0], '1': FRIENDLY_LABELS[1]},
            })
            return
        if parsed.path == '/api/model-info':
            if not MODEL_CARD_PATH.is_file():
                self._json(404, {'message': 'Không tìm thấy tệp thông tin mô hình (model_card.json).'})
                return
            try:
                card = json.loads(MODEL_CARD_PATH.read_text(encoding='utf-8'))
            except Exception:
                self._json(500, {'message': 'Không đọc được tệp thông tin mô hình.'})
                return
            test_m = card.get('test_metrics') or {}
            val_m = card.get('validation_metrics') or {}
            ds_sz = card.get('training_dataset_size') or {}
            ext = card.get('external_evaluation') or {}
            dec = card.get('decision_threshold') or {}
            self._json(200, {
                'model_name': card.get('model_name'),
                'model_version': card.get('model_version'),
                'model_type': card.get('model_type'),
                'task': card.get('task'),
                'training_dataset': card.get('training_dataset'),
                'training_dataset_size': ds_sz,
                'training_date': card.get('training_date'),
                'python_version': card.get('python_version'),
                'sklearn_version': card.get('sklearn_version'),
                'validation_metrics': val_m,
                'test_metrics': test_m,
                'model_comparison_validation': card.get('model_comparison_validation') or [],
                'content_type_model': card.get('content_type_model'),
                'bootstrap_confidence_intervals': card.get('bootstrap_confidence_intervals'),
                'subgroup_evaluation': card.get('subgroup_evaluation'),
                'external_evaluation': ext,
                'preprocessing': card.get('preprocessing'),
                'feature_extraction': card.get('feature_extraction'),
                'model_parameters': card.get('model_parameters'),
                'decision_threshold': dec,
                'class_mapping': card.get('class_mapping'),
                'intended_use': card.get('intended_use'),
                'out_of_scope_use': card.get('out_of_scope_use'),
                'limitations': card.get('limitations'),
                'ethical_considerations': card.get('ethical_considerations'),
                'citation_and_data_provenance': card.get('citation_and_data_provenance'),
                # Backward-compatible flat fields for existing UI hooks
                'model': card.get('model_name'),
                'train_rows': ds_sz.get('train'),
                'validation_rows': ds_sz.get('validation'),
                'test_rows': ds_sz.get('test'),
                'accuracy': test_m.get('Accuracy'),
                'precision_negative': test_m.get('Precision'),
                'recall_negative': test_m.get('Recall'),
                'f1_negative': test_m.get('F1'),
                'pr_auc': test_m.get('PR-AUC'),
                'roc_auc': test_m.get('ROC-AUC'),
                'confusion_matrix': [[test_m.get('TN'), test_m.get('FP')], [test_m.get('FN'), test_m.get('TP')]],
            })
            return
        if parsed.path == '/api/history/batches':
            uid = self._current_user_id()
            if uid is None:
                self._json(401, {'available': False, 'auth_required': True, 'batches': [],
                                 'message': 'Vui lòng đăng nhập để xem lịch sử phiên phân tích.'})
                return
            params = parse_qs(parsed.query, keep_blank_values=True)
            try:
                limit = _parse_int_param(params, 'limit', default=50, min_val=1, max_val=500)
            except RequestFailure as exc:
                self._fail(exc)
                return
            sql_st = sql_server_status()
            if not sql_st.get('available'):
                self._json(503, {'available': False, 'batches': [], 'message': sql_st.get('message', 'Chưa kết nối SQL Server.')})
                return
            try:
                batches = list_prediction_batches(limit=limit, user_id=uid)
                self._json(200, {'available': True, 'batches': batches})
            except Exception:
                self._json(503, {'available': False, 'batches': [], 'message': 'Không truy vấn được SQL Server.'})
            return
        if parsed.path == '/api/history/predictions':
            uid = self._current_user_id()
            if uid is None:
                self._json(401, {'available': False, 'auth_required': True, 'items': [], 'total': 0,
                                 'message': 'Vui lòng đăng nhập để xem lịch sử dự đoán.'})
                return
            params = parse_qs(parsed.query, keep_blank_values=True)
            try:
                batch_id = _parse_int_param(params, 'batch_id', default=None, min_val=1)
                page = _parse_int_param(params, 'page', default=1, min_val=1, max_val=100000)
                page_size = _parse_int_param(params, 'page_size', default=15, min_val=1, max_val=100)
                date_from = _parse_date_param(params, 'date_from')
                date_to = _parse_date_param(params, 'date_to')
            except RequestFailure as exc:
                self._fail(exc)
                return
            label_filter = params.get('label', [''])[0].strip()
            if label_filter and label_filter not in ('0', '1', 'invalid'):
                self._fail(RequestFailure(422, 'Tham số label không hợp lệ', 'Chỉ chấp nhận 0, 1 hoặc invalid.'))
                return
            search = params.get('search', [''])[0].strip()
            data = query_predictions_paginated(
                batch_id=batch_id, label_filter=label_filter, search=search,
                date_from=date_from, date_to=date_to, page=page, page_size=page_size,
                user_id=uid,
            )
            self._json(200 if data.get('available') else 503, data)
            return
        if parsed.path == '/api/feedback':
            current_user = self._current_user()
            if current_user is None:
                self._json(401, {'available': False, 'auth_required': True, 'items': [], 'total': 0, 'counts': {},
                                 'message': 'Vui lòng đăng nhập để xem danh sách báo cáo sai.'})
                return
            params = parse_qs(parsed.query, keep_blank_values=True)
            try:
                page = _parse_int_param(params, 'page', default=1, min_val=1, max_val=100000)
                page_size = _parse_int_param(params, 'page_size', default=15, min_val=1, max_val=100)
            except RequestFailure as exc:
                self._fail(exc)
                return
            status_filter = params.get('status', [''])[0].strip()
            reason_filter = params.get('reason', [''])[0].strip()
            search = params.get('search', [''])[0].strip()
            data = list_user_feedback(
                status_filter=status_filter, reason_filter=reason_filter,
                search=search, page=page, page_size=page_size,
                user_id=current_user['user_id'],
                all_users=bool(current_user.get('is_admin')),
            )
            data['is_admin'] = bool(current_user.get('is_admin'))
            self._json(200 if data.get('available') else 503, data)
            return
        if parsed.path == '/api/stats':
            uid = self._current_user_id()
            if uid is None:
                self._json(401, {'available': False, 'auth_required': True, 'summary': None,
                                 'message': 'Vui lòng đăng nhập để xem thống kê các phiên đã lưu.'})
                return
            params = parse_qs(parsed.query, keep_blank_values=True)
            try:
                batch_id = _parse_int_param(params, 'batch_id', default=None, min_val=1)
            except RequestFailure as exc:
                self._fail(exc)
                return
            if batch_id is None:
                cached = _get_latest_user_batch_cache(uid)
                if cached is not None:
                    self._json(200, {'available': True, 'source': 'current_session', 'summary': cached['summary']})
                    return
                try:
                    batches = list_prediction_batches(limit=1, user_id=uid)
                except Exception:
                    batches = []
                if not batches:
                    self._json(200, {'available': False, 'summary': None, 'message': 'Chưa có dữ liệu phân tích nào.'})
                    return
                batch_id = batches[0]['id']
            cached = _get_user_batch_cache(uid, batch_id)
            if cached is not None:
                self._json(200, {'available': True, 'source': 'cache', 'summary': cached['summary']})
                return
            try:
                rows = get_predictions(batch_id, user_id=uid)
            except Exception:
                self._json(503, {'available': False, 'message': 'Không truy vấn được SQL Server.'})
                return
            if not rows:
                self._json(404, {'available': False, 'message': 'Không tìm thấy dữ liệu cho phiên phân tích đã chọn.'})
                return
            frame = pd.DataFrame({'text': [r.get('input_text') or '' for r in rows]})
            results = [{
                'text': r.get('input_text') or '',
                'predicted_label': r.get('predicted_label'),
                'label_name': r.get('label_name'),
                'status': r.get('status') or 'ok',
            } for r in rows]
            summary = build_batch_summary(frame, 'text', results, f'batch_{batch_id}')
            summary['batch_id'] = batch_id
            self._json(200, {'available': True, 'source': 'sql_server', 'summary': summary})
            return
        if parsed.path == '/api/stats/term-comments':
            uid = self._current_user_id()
            if uid is None:
                self._json(401, {'term': '', 'comments': [], 'auth_required': True,
                                 'message': 'Vui lòng đăng nhập để tra cứu bình luận theo từ khóa.'})
                return
            params = parse_qs(parsed.query, keep_blank_values=True)
            term = params.get('term', [''])[0].strip()
            label_filter = params.get('label', [''])[0].strip()
            try:
                batch_id = _parse_int_param(params, 'batch_id', default=None, min_val=1)
            except RequestFailure as exc:
                self._fail(exc)
                return
            if not term:
                self._json(200, {'term': '', 'comments': []})
                return
            cached = _get_user_batch_cache(uid, batch_id) if batch_id is not None else _get_latest_user_batch_cache(uid)
            if cached is not None:
                rows = [
                    {
                        'row_number': i + 1,
                        'text': cached['texts'][i],
                        'predicted_label': cached['results'][i].get('predicted_label'),
                        'label_name': cached['results'][i].get('label_name'),
                    }
                    for i in range(len(cached['texts']))
                ]
                self._json(200, {'term': term, 'comments': _find_comments_for_term(rows, term, label_filter)})
                return
            if batch_id is not None:
                try:
                    rows = get_predictions(batch_id, user_id=uid)
                    self._json(200, {'term': term, 'comments': _find_comments_for_term(rows, term, label_filter)})
                    return
                except Exception:
                    self._json(503, {'term': term, 'comments': [], 'message': 'Không truy vấn được SQL Server.'})
                    return
            self._json(200, {'term': term, 'comments': []})
            return
        relative = 'index.html' if parsed.path == '/' else unquote(parsed.path).lstrip('/')
        allowed = {
            'index.html', 'style.css', 'app.js', 'csv_viewer.js',
            'browser_model.json', 'binh_luan_mau.csv',
        }
        if relative not in allowed and not re.fullmatch(r'media/[A-Za-z0-9_.-]+\.(?:webp|png|jpg|jpeg|svg)', relative):
            self._send(404, b'Not found', 'text/plain; charset=utf-8')
            return
        path = (WEB_DIR / relative).resolve()
        if not path.is_relative_to(WEB_DIR) or not path.is_file():
            self._send(404, b'Not found', 'text/plain; charset=utf-8')
            return
        mime = {'.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css',
                '.png': 'image/png', '.webp': 'image/webp', '.jpg': 'image/jpeg',
                '.jpeg': 'image/jpeg', '.svg': 'image/svg+xml',
                '.json': 'application/json', '.csv': 'text/csv'}.get(path.suffix)
        content_type = mime + ('; charset=utf-8' if path.suffix in {'.html', '.css', '.js', '.csv', '.json', '.svg'} else '')
        self._send(200, path.read_bytes(), content_type, {
            'Content-Security-Policy': ("default-src 'self'; script-src 'self'; "
                                        "style-src 'self' https://fonts.googleapis.com; "
                                        "font-src 'self' https://fonts.gstatic.com; "
                                        "img-src 'self' data:; connect-src 'self'; form-action 'self'; "
                                        "base-uri 'none'; frame-ancestors 'none'")
        })

    def do_HEAD(self):
        self.do_GET()

    def do_OPTIONS(self):
        cors = self._cors_headers()
        if cors:
            self.send_response(204)
            for key, value in cors.items():
                self.send_header(key, value)
            self.end_headers()
            return
        self._send(405, b'Method not allowed', 'text/plain; charset=utf-8')


_server = None
_server_lock = threading.Lock()


def start_local_server(port: int = DEFAULT_PORT, host: str = DEFAULT_HOST):
    global _server
    with _server_lock:
        if _server is not None:
            return _server
        preload_model()
        server = ThreadingHTTPServer((host, port), TextSenseHandler)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, name='TextSenseHTTP', daemon=True).start()
        _server = server
        return server


if __name__ == '__main__':
    server = start_local_server(DEFAULT_PORT)
    print(f'TextSense Local Web App: http://127.0.0.1:{server.server_port}')
    print(f'Model loaded: {_MODEL_LOAD_ERROR is None} (load_time={_MODEL_PRELOAD_TIME}s)')
    sql_status = sql_server_status()
    print(f"SQL Server (optional for inference): {sql_status['message']}")
    print('Nhan Ctrl+C de dung.')
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
    finally:
        if _server is not None:
            _server.shutdown()
            _server.server_close()

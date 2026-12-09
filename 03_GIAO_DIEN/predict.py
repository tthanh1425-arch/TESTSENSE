"""Inference with a locally trained artifact; prediction never trains or auto-labels data."""
import argparse
from functools import lru_cache
from pathlib import Path
import re
import warnings
import unicodedata

import joblib
import pandas as pd
import sklearn

BINARY_NAMES = {0: 'Không phân biệt (normal)', 1: 'Phân biệt chủng tộc/giới tính'}
OUTPUT = Path(__file__).resolve().parent.parent / '01_TRAIN_MODEL' / 'outputs'
RETWEET_PREFIX_RE = re.compile(r'^\s*rt\s+@[\w_]+\s*:?[ \t]*', flags=re.I)
URL_RE = re.compile(r'(?:https?://|www\.)\S+', flags=re.I)
USER_TOKEN_RE = re.compile(r'<\s*user\s*>', flags=re.I)
MENTION_RE = re.compile(r'@[\w_]+')
HASHTAG_RE = re.compile(r'#(\w+)')
ELONGATED_RE = re.compile(r'([a-z])\1{2,}')
_USER_PLACEHOLDER = ' tsusertoken '


def _is_emoji_char(ch: str) -> bool:
    cp = ord(ch)
    return (
        0x1F300 <= cp <= 0x1FAFF
        or 0x2600 <= cp <= 0x27BF
        or 0x1F1E0 <= cp <= 0x1F1FF
        or 0x2300 <= cp <= 0x23FF
    )


def _replace_emojis(text: str) -> str:
    """Chuyển ký tự emoji Unicode sang tên mô tả tiếng Anh bằng unicodedata (stdlib)."""
    out = []
    for ch in text:
        if _is_emoji_char(ch):
            name = unicodedata.name(ch, '')
            if name:
                out.append(f' {name.lower()} ')
        else:
            out.append(ch)
    return ''.join(out)


# Chuẩn hóa phủ định trước khi xóa dấu câu; nguồn CSV có cả "wasnt" và "was not".
# Không tự gán nhãn bằng từ khóa: các đặc trưng này được HỌC từ dữ liệu gắn nhãn.
PREPROCESSING_VERSION = 'textsense_clean_v3_context'
_CONTRACTIONS = {
    'aint': 'is not', 'cant': 'can not', 'cannot': 'can not',
    'wont': 'will not', 'shant': 'shall not',
}
for _stem, _base in (
    ('aren', 'are'), ('couldn', 'could'), ('didn', 'did'),
    ('doesn', 'does'), ('don', 'do'), ('hadn', 'had'),
    ('hasn', 'has'), ('haven', 'have'), ('isn', 'is'),
    ('mightn', 'might'), ('mustn', 'must'), ('needn', 'need'),
    ('shouldn', 'should'), ('wasn', 'was'), ('weren', 'were'),
    ('wouldn', 'would'),
):
    _CONTRACTIONS[_stem + 't'] = _base + ' not'
# Chấp nhận cả kiểu có dấu nháy ("wasn't") và đã mất nháy ("wasnt").
_CONTRACTIONS.update({
    (word[:-1] + "'t"): expanded for word, expanded in list(_CONTRACTIONS.items())
    if word.endswith('nt') and word not in {'cannot'}
})
_CONTRACTIONS_RE = re.compile(
    r'\b(?:' + '|'.join(re.escape(t) for t in sorted(_CONTRACTIONS, key=len, reverse=True)) + r')\b',
    flags=re.IGNORECASE,
)


def normalize_text(value) -> str:
    """Chuẩn hóa văn bản thống nhất cho TextSense (Single Source of Truth).

    Các bước: NFKC, emoji -> từ mô tả (unicodedata), bỏ RT/URL, chuẩn hóa @mention
    và giữ nguyên <user>, bỏ # của hashtag (giữ từ), chữ thường, mở rộng từ viết tắt
    phủ định (giữ no/not/nor/never/neither), bỏ dấu câu, rút gọn chữ kéo dài (sooo -> so),
    chuẩn hóa khoảng trắng.

    Idempotent: normalize_text(normalize_text(x)) == normalize_text(x).
    PHẢI đồng bộ chính xác giữa notebook và 03_GIAO_DIEN/predict.py.
    """
    if value is None or pd.isna(value):
        return ''
    value = unicodedata.normalize('NFKC', str(value)).replace('’', "'")
    value = _replace_emojis(value)
    value = RETWEET_PREFIX_RE.sub(' ', value)
    value = URL_RE.sub(' ', value)
    value = USER_TOKEN_RE.sub(_USER_PLACEHOLDER, value)
    value = MENTION_RE.sub(_USER_PLACEHOLDER, value)
    value = HASHTAG_RE.sub(r' \1 ', value)
    value = value.casefold()
    value = _CONTRACTIONS_RE.sub(lambda m: _CONTRACTIONS[m.group(0)], value)
    value = re.sub(r'[^\w\s]', ' ', value, flags=re.UNICODE)
    value = value.replace('_', ' ')
    value = ELONGATED_RE.sub(r'\1', value)
    value = re.sub(r'\btsusertoken\b', '<user>', value)
    return ' '.join(value.split())


VIETNAMESE_MARKS = set('àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵđ')
MAX_TEXT_CHARS = 2000
URL_PATTERN = re.compile(r'(?:https?://|www\.|(?:x|twitter)\.com/)\S+', flags=re.I)


def vietnamese_warning(value):
    letters = [c for c in str(value).lower() if c.isalpha()]
    return len(letters) > 0 and sum(c in VIETNAMESE_MARKS for c in letters) / len(letters) > 0.03


@lru_cache(maxsize=4)
def _load_artifact_cached(path_text, mtime_ns, file_size):
    artifact = joblib.load(path_text)
    if not isinstance(artifact, dict) or 'pipeline' not in artifact or 'class_names' not in artifact:
        raise ValueError('Artifact không đúng cấu trúc TextSense. Hãy kiểm tra lại 01_TRAIN_MODEL/Master_Project.ipynb.')
    return artifact


def load_artifact(model_path):
    path = Path(model_path).resolve()
    if not path.is_file():
        raise FileNotFoundError('Không tìm thấy tệp mô hình đã huấn luyện (best_model.joblib).')
    stat = path.stat()
    return _load_artifact_cached(str(path), stat.st_mtime_ns, stat.st_size)


def predict(model_path, texts, batch_size=512):
    artifact = load_artifact(model_path)  # Cached by file path, modification time and size.
    trained_version = artifact.get('sklearn_version')
    if trained_version and trained_version != sklearn.__version__:
        warnings.warn(
            f'Model trained with scikit-learn {trained_version}; current version is {sklearn.__version__}.',
            RuntimeWarning
        )
    if batch_size < 1:
        raise ValueError('batch_size must be a positive integer.')
    prep_ver = artifact.get('preprocessing_version')
    if prep_ver and prep_ver != PREPROCESSING_VERSION:
        warnings.warn(
            f'Model preprocessing version ({prep_ver}) does not match current ({PREPROCESSING_VERSION}).',
            RuntimeWarning
        )
    model = artifact['pipeline']
    raw_texts = [str(text) if text is not None else '' for text in texts]
    cleaned = [normalize_text(text) for text in raw_texts]
    model_inputs = cleaned
    statuses = []
    eligible = []
    for index, value in enumerate(cleaned):
        raw_value = raw_texts[index].strip()
        if URL_PATTERN.fullmatch(raw_value):
            statuses.append('Đây là đường dẫn, không phải nội dung bình luận')
        elif not value:
            statuses.append('Văn bản rỗng')
        elif len(value) > MAX_TEXT_CHARS:
            statuses.append(f'Vượt quá {MAX_TEXT_CHARS:,} ký tự')
        elif vietnamese_warning(value):
            statuses.append('Văn bản có dấu tiếng Việt; mô hình được huấn luyện trên dữ liệu tiếng Anh, không trả nhãn.')
        else:
            statuses.append('ok')
            eligible.append(index)

    score_type = artifact.get('score_type')
    use_proba = (score_type == 'predict_proba') or (score_type != 'decision_function' and hasattr(model, 'predict_proba'))
    default_thr = 0.5 if use_proba else 0.0
    threshold = float(artifact.get('threshold', default_thr))

    predictions = {}
    scores = {}
    for start in range(0, len(eligible), batch_size):
        indices = eligible[start:start + batch_size]
        texts_batch = [model_inputs[i] for i in indices]
        if artifact.get('task') == 'binary':
            if use_proba:
                batch_scores = model.predict_proba(texts_batch)[:, 1]
            else:
                batch_scores = model.decision_function(texts_batch)
            codes = (batch_scores >= threshold).astype(int)
            for index, code, score in zip(indices, codes, batch_scores):
                predictions[index] = int(code)
                scores[index] = float(score)
        else:
            codes = model.predict(texts_batch)
            for index, code in zip(indices, codes):
                predictions[index] = int(code)

    results = []
    for index, original in enumerate(texts):
        if statuses[index] != 'ok':
            results.append({
                'text': original, 'predicted_label': None, 'label_name': None,
                'task': artifact['task'], 'probability': None, 'decision_score': None,
                'threshold': threshold, 'decision_threshold': threshold,
                'score_type': 'predict_proba' if use_proba else 'decision_function',
                'status': statuses[index]
            })
            continue
        code = predictions[index]
        row = {
            'text': original, 'predicted_label': code,
            'label_name': (BINARY_NAMES[code] if artifact['task'] == 'binary'
                           else artifact['class_names'][code]),
            'task': artifact['task'], 'status': 'ok'
        }
        if index in scores:
            row['probability'] = scores[index] if use_proba else None
            row['decision_score'] = scores[index]
            row['threshold'] = threshold
            row['decision_threshold'] = threshold
            row['score_type'] = 'predict_proba' if use_proba else 'decision_function'
        results.append(row)
    return results


TYPE_MODEL_PATH = OUTPUT / 'type_model.joblib'
ROBERTA_MODEL_DIR = OUTPUT / 'roberta_hate_speech'
ROBERTA_THRESHOLD = 0.50
TYPE_LABELS_VI = {
    'race': 'Phân biệt chủng tộc (race)',
    'gender': 'Phân biệt giới tính (gender)',
    'both': 'Cả chủng tộc & giới tính (both)',
}
EXPLANATION_NOTICE = (
    'Giải thích dựa trên trọng số tuyến tính (TF-IDF × hệ số Logistic Regression L1) của các từ/cụm từ '
    'có mặt trong câu đã chuẩn hóa. Đây là tín hiệu toán học của mô hình, không kết luận ý định của tác giả.'
)


@lru_cache(maxsize=2)
def _load_type_artifact_cached(path_text, mtime_ns, file_size):
    artifact = joblib.load(path_text)
    if not isinstance(artifact, dict) or 'pipeline' not in artifact:
        raise ValueError('Type model artifact không hợp lệ.')
    return artifact


def load_type_artifact(type_model_path=TYPE_MODEL_PATH):
    path = Path(type_model_path).resolve()
    if not path.is_file():
        return None
    stat = path.stat()
    return _load_type_artifact_cached(str(path), stat.st_mtime_ns, stat.st_size)


def predict_content_types(texts, predicted_labels, type_model_path=TYPE_MODEL_PATH):
    """GĐ8-C: Phân loại loại nội dung (race / gender / both) CHỈ cho các mẫu có predicted_label == 1."""
    n = len(texts)
    out = [None] * n
    artifact = load_type_artifact(type_model_path)
    if artifact is None:
        return out
    pos_indices = [i for i, lbl in enumerate(predicted_labels) if lbl == 1]
    if not pos_indices:
        return out
    pipe = artifact['pipeline']
    cleaned_pos = [normalize_text(texts[i]) for i in pos_indices]
    preds = pipe.predict(cleaned_pos)
    probs = pipe.predict_proba(cleaned_pos) if hasattr(pipe, 'predict_proba') else None
    classes = list(pipe.classes_)
    for idx_in_batch, orig_idx in enumerate(pos_indices):
        code = str(preds[idx_in_batch])
        entry = {
            'code': code,
            'label': TYPE_LABELS_VI.get(code, code),
        }
        if probs is not None:
            entry['probabilities'] = {str(c): round(float(p), 4) for c, p in zip(classes, probs[idx_in_batch])}
        out[orig_idx] = entry
    return out


def explain_prediction(model_path, text, top_k=6):
    """GĐ8-B: Giải thích đóng góp đặc trưng từ đúng coef_ của LogisticRegression L1 trên văn bản đã chuẩn hóa.

    Chỉ trả về các đặc trưng thực sự có mặt trong đầu vào (tfidf > 0).
    """
    artifact = load_artifact(model_path)
    pipe = artifact['pipeline']
    cleaned = normalize_text(text)
    if not cleaned:
        return {
            'available': False,
            'cleaned_text': '',
            'hate_terms': [],
            'non_hate_terms': [],
            'notice': EXPLANATION_NOTICE,
        }
    steps = getattr(pipe, 'named_steps', {})
    vec = steps.get('tfidf') or (pipe.steps[0][1] if getattr(pipe, 'steps', None) else None)
    clf = steps.get('clf') or (pipe.steps[-1][1] if getattr(pipe, 'steps', None) else None)
    if vec is None or clf is None or not hasattr(clf, 'coef_'):
        return {
            'available': False,
            'cleaned_text': cleaned,
            'hate_terms': [],
            'non_hate_terms': [],
            'notice': EXPLANATION_NOTICE,
        }
    X = vec.transform([cleaned])
    feature_names = vec.get_feature_names_out()
    coef = clf.coef_[0]
    row = X.tocoo()
    hate_terms = []
    non_hate_terms = []
    for col_idx, tfidf_val in zip(row.col, row.data):
        weight = float(coef[col_idx])
        contrib = float(tfidf_val * weight)
        if abs(contrib) < 1e-6:
            continue
        item = {
            'term': str(feature_names[col_idx]),
            'contribution': round(contrib, 4),
            'weight': round(weight, 4),
            'direction': 'hate' if contrib > 0 else 'non_hate',
        }
        if contrib > 0:
            hate_terms.append(item)
        else:
            non_hate_terms.append(item)
    hate_terms.sort(key=lambda x: -x['contribution'])
    non_hate_terms.sort(key=lambda x: x['contribution'])
    return {
        'available': True,
        'cleaned_text': cleaned,
        'hate_terms': hate_terms[:top_k],
        'non_hate_terms': non_hate_terms[:top_k],
        'notice': EXPLANATION_NOTICE,
    }


@lru_cache(maxsize=1)
def _load_roberta_cached(dir_text):
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(dir_text, local_files_only=True)
    model = AutoModelForSequenceClassification.from_pretrained(dir_text, local_files_only=True)
    model.eval()
    hate_idx = next(
        (i for i, lbl in model.config.id2label.items() if 'hate' in str(lbl).lower() and 'not' not in str(lbl).lower()),
        1,
    )
    return tokenizer, model, int(hate_idx), torch


def is_roberta_available(model_dir=ROBERTA_MODEL_DIR) -> bool:
    p = Path(model_dir)
    return p.is_dir() and (p / 'config.json').is_file()


def predict_roberta(texts, model_dir=ROBERTA_MODEL_DIR, threshold=ROBERTA_THRESHOLD, batch_size=32):
    """Suy luận ngữ nghĩa bằng RoBERTa (facebook/roberta-hate-speech-dynabench-r4-target) chạy 100% offline.

    Giữ nguyên quy tắc kiểm tra đầu vào (URL, rỗng, >2000 ký tự, tiếng Việt có dấu).
    """
    tokenizer, model, hate_idx, torch = _load_roberta_cached(str(Path(model_dir).resolve()))
    raw_texts = [str(text) if text is not None else '' for text in texts]
    cleaned = [normalize_text(text) for text in raw_texts]
    statuses = []
    eligible = []
    for index, value in enumerate(cleaned):
        raw_value = raw_texts[index].strip()
        if URL_PATTERN.fullmatch(raw_value):
            statuses.append('Đây là đường dẫn, không phải nội dung bình luận')
        elif not value:
            statuses.append('Văn bản rỗng')
        elif len(value) > MAX_TEXT_CHARS:
            statuses.append(f'Vượt quá {MAX_TEXT_CHARS:,} ký tự')
        elif vietnamese_warning(value):
            statuses.append('Văn bản có dấu tiếng Việt; mô hình được huấn luyện trên dữ liệu tiếng Anh, không trả nhãn.')
        else:
            statuses.append('ok')
            eligible.append(index)

    thr = float(threshold)
    predictions = {}
    scores = {}
    with torch.no_grad():
        for start in range(0, len(eligible), batch_size):
            indices = eligible[start:start + batch_size]
            # Đưa văn bản gốc đã strip (giữ nguyên cấu trúc ngữ pháp & dấu câu cho RoBERTa hiểu ngữ nghĩa ngầm)
            batch_inputs = [raw_texts[i].strip() for i in indices]
            enc = tokenizer(batch_inputs, padding=True, truncation=True, max_length=160, return_tensors='pt')
            logits = model(**enc).logits
            probs = torch.softmax(logits, dim=-1)[:, hate_idx].cpu().tolist()
            for idx, prob in zip(indices, probs):
                scores[idx] = float(prob)
                predictions[idx] = int(prob >= thr)

    results = []
    for index, original in enumerate(texts):
        if statuses[index] != 'ok':
            results.append({
                'text': original, 'predicted_label': None, 'label_name': None,
                'task': 'binary', 'probability': None, 'decision_score': None,
                'threshold': thr, 'decision_threshold': thr,
                'score_type': 'predict_proba',
                'model_backend': 'roberta-hate-speech-dynabench-r4-target',
                'status': statuses[index],
            })
            continue
        code = predictions[index]
        prob = scores[index]
        results.append({
            'text': original,
            'predicted_label': code,
            'label_name': BINARY_NAMES[code],
            'task': 'binary',
            'probability': prob,
            'decision_score': prob,
            'threshold': thr,
            'decision_threshold': thr,
            'score_type': 'predict_proba',
            'model_backend': 'roberta-hate-speech-dynabench-r4-target',
            'status': 'ok',
        })
    return results


def predict_secondary_opinion(texts, model_dir=ROBERTA_MODEL_DIR, threshold=ROBERTA_THRESHOLD, batch_size=32):
    """Ý kiến tham khảo thứ hai bằng RoBERTa cục bộ (KHÔNG phải kết luận chính của hệ thống)."""
    if not is_roberta_available(model_dir):
        return None
    rows = predict_roberta(texts, model_dir=model_dir, threshold=threshold, batch_size=batch_size)
    out = []
    for r in rows:
        code = r.get('predicted_label')
        out.append({
            'model_name': 'RoBERTa Hate Speech (Dynabench-R4)',
            'is_primary': False,
            'role': 'Ý kiến tham khảo thứ hai (không phải kết luận chính)',
            'predicted_label': code,
            'label_name': BINARY_NAMES[code] if code in BINARY_NAMES else None,
            'probability': r.get('probability'),
            'threshold': float(threshold),
            'status': r.get('status'),
        })
    return out


def predict_active(model_path, texts, batch_size=512):
    """Kết luận chính luôn sử dụng mô hình đã khóa best_model.joblib (ngưỡng 0.18811216011696025)."""
    return predict(model_path, texts, batch_size=max(batch_size, 512))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--task', choices=['binary'], default='binary')
    parser.add_argument('--text')
    parser.add_argument('--csv', type=Path)
    parser.add_argument('--column', default='text')
    parser.add_argument('--out', type=Path, default=OUTPUT / 'inference.csv')
    args = parser.parse_args()
    if (args.text is None) == (args.csv is None):
        parser.error('Specify exactly one of --text or --csv')
    model_path = OUTPUT / 'best_model.joblib'
    if not model_path.exists():
        parser.error('No model: best_model.joblib. Run 01_TRAIN_MODEL/Master_Project.ipynb first.')
    if args.csv:
        frame = pd.read_csv(args.csv)
        if args.column not in frame:
            parser.error(f'Missing column {args.column}')
        texts = frame[args.column].fillna('').astype(str).tolist()
    else:
        texts = [args.text]
    result = predict(model_path, texts)
    if args.csv:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(result).to_csv(args.out, index=False, encoding='utf-8-sig')
        print(f'Saved to {args.out}')
    else:
        print(result[0])


if __name__ == '__main__':
    main()

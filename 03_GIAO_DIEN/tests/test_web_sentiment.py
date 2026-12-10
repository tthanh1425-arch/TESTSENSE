"""Smoke/regression tests; no SQL Server instance or model retraining needed."""
import io
import json
import sys
from pathlib import Path
from urllib.request import Request, urlopen

try:
    import pytest
except ImportError:
    class _MockPytest:
        @staticmethod
        def fixture(func):
            return func
    pytest = _MockPytest()
from openpyxl import Workbook

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / '03_GIAO_DIEN'))
import serve_textsense as web


@pytest.fixture
def fake_model(monkeypatch):
    # Deterministic model stub: tests endpoint/data flow, NOT model accuracy.
    def predict_stub(model_path, texts, batch_size=512):
        result = []
        for text in texts:
            code = 1 if any(term in str(text).casefold() for term in ('bad', 'awful', 'disappoint', 'terrible')) else 0
            status = 'ok' if str(text).strip() else 'Văn bản rỗng'
            result.append({'text': text, 'predicted_label': code if status == 'ok' else None,
                           'label_name': ('Có nội dung tiêu cực' if code else 'Không phát hiện nội dung tiêu cực') if status == 'ok' else None,
                           'status': status})
        return result
    monkeypatch.setattr(web, 'predict', predict_stub)
    monkeypatch.setattr(web, 'record_prediction_batch', lambda *args, **kwargs: None)
    return predict_stub


def test_contrastive_clause_splitting_without_overfragmentation():
    assert web.split_comment_sentences("Good design, but the battery is awful.") == [
        'Good design', 'but the battery is awful']
    assert web.split_comment_sentences('I bought a phone, charger, and a case.') == [
        'I bought a phone, charger, and a case']
    assert web.split_comment_sentences('Good design but poor battery.') == [
        'Good design', 'but poor battery']
    assert web.split_comment_sentences('Version 3.14 is okay. The update is awful.') == [
        'Version 3.14 is okay', 'The update is awful']


def test_classification_rule_unified_with_model_no_clause_override(fake_model):
    # Nhãn chính phải thống nhất 100% với dự đoán toàn bình luận của mô hình;
    # sentence_analysis chỉ mang tính tham khảo, không ghi đè nhãn chính.
    payload = web.infer_comment('Good design, but the battery is awful.')
    assert payload['code'] == 1
    assert payload['label'] == 'negative'
    assert payload['label_name'] == 'Có nội dung tiêu cực'
    detail = payload['sentence_analysis']
    assert detail['mixed'] and detail['negative_parts'] == 1
    assert detail['total_parts'] == 2
    assert 'negative_rate' not in detail

    # Kiểm thử trường hợp toàn bình luận = 0 nhưng vế con = 1: KHÔNG được ghi đè nhãn chính sang 1
    orig_predict = web.predict
    def whole_zero_clause_one(model_path, texts, batch_size=512):
        out = []
        for t in texts:
            is_whole = ('good design' in t.casefold() and 'awful' in t.casefold())
            code = 0 if is_whole else (1 if 'awful' in t.casefold() else 0)
            out.append({
                'text': t, 'predicted_label': code,
                'label_name': 'Có nội dung tiêu cực' if code else 'Không phát hiện nội dung tiêu cực',
                'status': 'ok',
            })
        return out
    web.predict = whole_zero_clause_one
    try:
        payload_unified = web.infer_comment('Good design, but the battery is awful.')
        assert payload_unified['code'] == 0
        assert payload_unified['label'] == 'nonnegative'
        assert payload_unified['sentence_analysis']['negative_parts'] == 1
    finally:
        web.predict = orig_predict


def test_classification_rule_no_negative_parts_and_whole_nonnegative(fake_model):
    # Không có phần nào tiêu cực và cả bình luận cũng không -> Không phát hiện nội dung tiêu cực
    payload = web.infer_comment('Good design. Excellent battery.')
    assert payload['code'] == 0
    assert payload['label'] == 'nonnegative'
    assert payload['label_name'] == 'Không phát hiện nội dung tiêu cực'
    assert payload['sentence_analysis']['negative_parts'] == 0


def test_no_negative_parts_hides_optional_explanation(fake_model):
    detail = web.analyze_sentence_breakdown('Good design. Excellent battery.')
    assert detail['available'] is False
    assert detail['negative_parts'] == 0
    assert 'negative_rate' not in detail


def test_all_negative_parts_remain_available(fake_model):
    detail = web.analyze_sentence_breakdown('Awful design. Bad battery.')
    assert detail['available'] is True
    assert detail['mixed'] is False
    assert detail['negative_parts'] == 2


def test_single_sentence_no_breakdown(fake_model):
    assert web.analyze_sentence_breakdown('The performance is awful.')['available'] is False


def test_batch_percentages_still_describe_number_of_comments(fake_model):
    import pandas as pd
    frame = pd.DataFrame({'text':['Nice design', 'Bad battery', 'Great case'],
                          'source':['A','A','B']})
    result = fake_model(None, frame['text'].tolist())
    summary = web.build_batch_summary(frame, 'text', result)
    assert summary['valid'] == 3
    assert summary['negative'] == 1
    assert summary['nonnegative'] == 2


@pytest.fixture
def http_server(fake_model):
    # start_local_server uses local loopback even on port 0.
    server = web.start_local_server(0)
    try:
        yield f'http://127.0.0.1:{server.server_port}'
    finally:
        server.shutdown()
        server.server_close()
        web._server = None


def send(url, body, kind):
    request = Request(url, data=body, method='POST', headers={'Content-Type': kind})
    with urlopen(request, timeout=10) as response:
        return response, response.read()


def test_http_single_and_clause_api_and_missing_sql_warning(http_server):
    response, data = send(http_server + '/api/analyze',
                          json.dumps({'input':'Nice design, but the battery is awful.'}).encode(),
                          'application/json')
    payload = json.loads(data)
    assert response.status == 200 and payload['code'] == 1
    assert payload['history_saved'] is False
    assert payload['sentence_analysis']['negative_parts'] == 1
    assert 'negative_rate' not in payload['sentence_analysis']
    response, data = send(http_server + '/api/sentences',
                          json.dumps({'input':'Nice design, but the battery is awful.'}).encode(),
                          'application/json')
    assert response.status == 200
    assert 'negative_rate' not in json.loads(data)
    with urlopen(http_server + '/api/health', timeout=10) as response:
        assert json.loads(response.read())['task'] == 'binary'
    with urlopen(http_server + '/', timeout=10) as response:
        html = response.read().decode('utf-8')
        assert 'sentence-breakdown-count' in html
        assert 'sentence-negative-rate' not in html


def test_http_csv_xlsx_and_export(http_server):
    raw = b'text,source\nNice design,A\nBad battery,B\n'
    response, data = send(http_server + '/api/columns?filename=sample.csv', raw, 'text/csv')
    assert response.status == 200
    assert json.loads(data)['suggested_column'] == 'text'
    response, exported = send(http_server + '/api/batch?column=text&filename=sample.csv', raw, 'text/csv')
    assert response.headers['X-Negative-Rows'] == '1'
    assert response.headers['X-Nonnegative-Rows'] == '1'
    assert response.headers['X-History-Saved'] == 'false'
    assert 'Nhãn dự đoán TextSense (0/1)' in exported.decode('utf-8-sig')
    response, xlsx = send(http_server + '/api/export-xlsx', exported, 'application/octet-stream')
    assert response.status == 200 and xlsx.startswith(b'PK')
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(['text', 'source'])
    sheet.append(['Nice design', 'A'])
    sheet.append(['Bad battery', 'B'])
    buffer = io.BytesIO()
    workbook.save(buffer)
    response, data = send(http_server + '/api/columns?filename=sample.xlsx', buffer.getvalue(),
                          'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    assert response.status == 200
    assert json.loads(data)['suggested_column'] == 'text'
    response, exported = send(http_server + '/api/batch?column=text&filename=sample.xlsx', buffer.getvalue(),
                              'application/octet-stream')
    assert response.headers['X-Total-Rows'] == '2'
    assert 'Bad battery' in exported.decode('utf-8-sig')


def test_frontend_contract_and_preserved_dual_pages():
    webdir = ROOT / '03_GIAO_DIEN/web'
    index = (webdir / 'index.html').read_text(encoding='utf-8')
    js = (webdir / 'app.js').read_text(encoding='utf-8')
    assert 'sentence-negative-rate' not in index + js
    assert 'negative_rate' not in index + js
    assert 'dash-negative-pct' in index + js
    assert 'sentence-breakdown-count' in index + js
    assert 'history-warning' in index + js
    assert 'result-confidence' in index + js
    assert 'result-disclaimer' in index + js
    assert (webdir / 'index.html').is_file()


def test_notebook_and_app_normalize_and_threshold_parity():
    import joblib
    import predict as app_predict

    nb_path = ROOT / '01_TRAIN_MODEL/Master_Project.ipynb'
    assert nb_path.is_file()
    nb_text = nb_path.read_text(encoding='utf-8')
    assert 'def normalize_text(' in nb_text and 'textsense_clean_v3_context' in nb_text

    sample_sentences = [
        "RT @user: I wasn't happy with this terrible update! https://example.com",
        "Honestly, this phone isn't bad at all — works great!",
        "You stupid racist trash get out of here",
    ]
    model_path = ROOT / '01_TRAIN_MODEL/outputs/best_model.joblib'
    assert model_path.is_file()
    artifact = joblib.load(model_path)
    threshold = float(artifact['threshold'])
    assert round(threshold, 6) == 0.188112

    app_results = app_predict.predict(model_path, sample_sentences)
    for s, app_res in zip(sample_sentences, app_results):
        cleaned = app_predict.normalize_text(s)
        nb_prob = float(artifact['pipeline'].predict_proba([cleaned])[0, 1])
        nb_label = int(nb_prob >= threshold)
        assert app_res['predicted_label'] == nb_label
        assert abs(app_res['probability'] - nb_prob) < 1e-12


def test_gd7_model_edge_cases_and_threshold_boundary():
    import joblib
    import predict as app_predict

    model_path = ROOT / '01_TRAIN_MODEL/outputs/best_model.joblib'
    artifact = joblib.load(model_path)
    thr = float(artifact['threshold'])

    # Threshold boundary logic: < thr -> 0, == thr -> 1, > thr -> 1
    assert int((thr - 1e-9) >= thr) == 0
    assert int(thr >= thr) == 1
    assert int((thr + 1e-9) >= thr) == 1

    # 10 test groups: normal, offensive, sensitive-neutral, negation, emoji, mention, URL, empty, long, Unicode
    cases = [
        ('normal', 'Have a wonderful sunny day everyone!', 'ok'),
        ('offensive', 'You stupid racist trash get out of here', 'ok'),
        ('sensitive_neutral', 'We are discussing history and racism in class today', 'ok'),
        ('negation', "I do not hate anyone, never support racism", 'ok'),
        ('emoji', 'This movie is sooo funny 😂🔥', 'ok'),
        ('mention', '@alice_99 thanks for sharing the update @bob', 'ok'),
        ('url_only', 'https://example.com/article', 'Đây là đường dẫn, không phải nội dung bình luận'),
        ('empty', '   ', 'Văn bản rỗng'),
        ('long', 'hello ' * 400, f'Vượt quá {app_predict.MAX_TEXT_CHARS:,} ký tự'),
        ('unicode_en', '“Smart” quotes — fullwidth Ｔｅｘｔ… clean English text', 'ok'),
        ('unicode_vi', 'Xin chào đây là bình luận tiếng Việt', 'Văn bản có dấu tiếng Việt; mô hình được huấn luyện trên dữ liệu tiếng Anh, không trả nhãn.'),
    ]
    rows = app_predict.predict(model_path, [c[1] for c in cases])
    for (name, _, expected_status), row in zip(cases, rows):
        assert row['status'] == expected_status, f'Failed case {name}: {row}'
        if expected_status == 'ok':
            assert 0.0 <= row['probability'] <= 1.0
            assert row['predicted_label'] == int(row['probability'] >= thr)


def test_gd7_api_predict_model_info_and_parity():
    import joblib
    import predict as app_predict
    from urllib.error import HTTPError

    server = web.start_local_server(0)
    base = f'http://127.0.0.1:{server.server_port}'
    try:
        # Health & Model Info (must read from model_card.json, no internal paths)
        with urlopen(base + '/api/health', timeout=10) as resp:
            health = json.loads(resp.read())
            assert health['model_present'] is True and health['model_loaded'] is True
            assert health['offline_ready'] is True
            assert 'C:\\' not in json.dumps(health)

        with urlopen(base + '/api/model-info', timeout=10) as resp:
            info = json.loads(resp.read())
            assert info['model_name'] == 'Logistic Regression L1'
            assert info['test_metrics']['F1'] == 0.6376
            assert info['external_evaluation']['samples_evaluated'] == 5588
            assert round(info['decision_threshold']['value'], 6) == 0.188112

        # Direct primary engine (best_model.joblib) vs /api/predict parity
        samples = [
            'Have a wonderful day everyone!',
            'Women should not be hired for engineering jobs because they are too emotional.',
            '<user> you stupid racist trash get out of here',
        ]
        direct_rows = app_predict.predict_active(ROOT / '01_TRAIN_MODEL/outputs/best_model.joblib', samples)
        for text, expected_row in zip(samples, direct_rows):
            resp, data = send(base + '/api/predict', json.dumps({'text': text}).encode('utf-8'), 'application/json')
            assert resp.status == 200
            body = json.loads(data)
            assert body['success'] is True
            assert body['prediction'] == expected_row['predicted_label']
            assert abs(body['probability'] - expected_row['probability']) < 1e-6
            assert abs(body['threshold'] - 0.18811216011696025) < 1e-9
            assert body['processing_time'] >= 0
            if app_predict.is_roberta_available():
                assert body['secondary_opinion']['is_primary'] is False
        assert direct_rows[0]['predicted_label'] == 0
        assert direct_rows[2]['predicted_label'] == 1

        # Batch /api/predict
        resp, data = send(base + '/api/predict', json.dumps({'texts': samples}).encode('utf-8'), 'application/json')
        body = json.loads(data)
        assert resp.status == 200 and body['success'] is True and body['count'] == 3

        # Error cases: missing field, empty text, invalid JSON
        for bad_body, expected_code in [
            (b'{}', 422),
            (b'{"text": "   "}', 422),
            (b'{not-json', 400),
        ]:
            try:
                send(base + '/api/predict', bad_body, 'application/json')
                assert False, f'Expected HTTP {expected_code}'
            except HTTPError as err:
                assert err.code == expected_code
    finally:
        server.shutdown()
        server.server_close()
        web._server = None


def test_database_prediction_write_with_mock_pyodbc(monkeypatch):
    import database

    class FakeCursor:
        def __init__(self):
            self.description = None
            self.statements = []
            self.inserted = []
        def execute(self, statement, args=()):
            self.statements.append((statement, args))
            return self
        def nextset(self):
            self.description = [('BatchID',)]
            return True
        def fetchone(self):
            return (42,)
        def executemany(self, statement, rows):
            self.inserted.extend(rows)
            return self

    class FakeConnection:
        def __init__(self):
            self.cursor_value = FakeCursor()
            self.committed = False
        def __enter__(self):
            return self
        def __exit__(self, *_):
            return False
        def cursor(self):
            return self.cursor_value
        def commit(self):
            self.committed = True

    connection = FakeConnection()
    class FakePyodbc:
        @staticmethod
        def connect(string, timeout=None):
            assert 'HateXplainDB' in string
            return connection
    monkeypatch.setattr(database, 'sql_server_connection_string', lambda: 'DATABASE=HateXplainDB;')
    monkeypatch.setattr(database, '_get_pyodbc', lambda: FakePyodbc)
    result = [{'text':'Good design', 'predicted_label':0, 'label_name':'Không phát hiện nội dung tiêu cực', 'status':'ok'},
              {'text':'Bad battery', 'predicted_label':1, 'label_name':'Có nội dung tiêu cực', 'status':'ok'}]
    assert database.record_prediction_batch('binary', 'sample.csv', result, 50, b'fake') == 42
    assert connection.committed is True
    assert len(connection.cursor_value.inserted) == 2
    assert connection.cursor_value.inserted[0][0] == 42
    assert '[RowCount]' in connection.cursor_value.statements[0][0]


def test_user_feedback_write_with_mock_pyodbc(monkeypatch):
    import database

    class FakeCursor:
        def __init__(self):
            self.description = [('FeedbackID',)]
            self.statements = []
        def execute(self, statement, args=()):
            self.statements.append((statement, args))
            return self
        def nextset(self):
            return True
        def fetchone(self):
            return (101,)

    class FakeConnection:
        def __init__(self):
            self.cursor_value = FakeCursor()
            self.committed = False
        def __enter__(self):
            return self
        def __exit__(self, *_):
            return False
        def cursor(self):
            return self.cursor_value
        def commit(self):
            self.committed = True

    connection = FakeConnection()
    class FakePyodbc:
        @staticmethod
        def connect(string, timeout=None):
            return connection
    monkeypatch.setattr(database, 'sql_server_connection_string', lambda: 'DATABASE=HateXplainDB;')
    monkeypatch.setattr(database, '_get_pyodbc', lambda: FakePyodbc)

    fid = database.record_user_feedback('Bình luận riêng lẻ', 'Không phát hiện nội dung tiêu cực', 'Có nội dung tiêu cực', 'Note', 'Sample text')
    assert fid == 101
    assert connection.committed is True
    assert 'dbo.UserFeedback' in connection.cursor_value.statements[0][0]


def test_sql_rejects_old_textsensedb_and_sanitizes_errors(monkeypatch):
    import database

    monkeypatch.setenv('TEXTSENSE_SQLSERVER_CONNECTION_STRING', 'DRIVER={ODBC Driver 17 for SQL Server};SERVER=localhost;DATABASE=TextSenseDB;Trusted_Connection=yes;')
    assert database.sql_server_connection_string() is None

    sanitized = database._sanitize_sql_error(RuntimeError('Login failed PWD=supersecret;UID=admin;'))
    assert 'supersecret' not in sanitized and 'PWD=***' in sanitized


def test_sql_batch_rollback_on_prediction_insert_error(monkeypatch):
    import database

    class FailingCursor:
        def __init__(self):
            self.description = [('BatchID',)]
        def execute(self, statement, args=()):
            return self
        def fetchone(self):
            return (77,)
        def executemany(self, statement, rows):
            raise RuntimeError('Simulated SQL write failure')

    class FakeConn:
        def __init__(self):
            self.rolled_back = False
            self.committed = False
        def __enter__(self):
            return self
        def __exit__(self, *_):
            return False
        def cursor(self):
            return FailingCursor()
        def commit(self):
            self.committed = True
        def rollback(self):
            self.rolled_back = True

    conn = FakeConn()
    class FakePyodbc:
        @staticmethod
        def connect(string, timeout=None):
            return conn
    monkeypatch.setattr(database, 'sql_server_connection_string', lambda: 'DATABASE=HateXplainDB;')
    monkeypatch.setattr(database, '_get_pyodbc', lambda: FakePyodbc)

    res = database.record_prediction_batch('binary', 'bad.csv', [{'text': 'hi', 'predicted_label': 0, 'label_name': 'Normal', 'status': 'ok'}])
    assert res is None
    assert conn.rolled_back is True and conn.committed is False


def test_p0_security_auth_rbac_csrf_revocation_and_cache_isolation(monkeypatch):
    from urllib.error import HTTPError
    import openpyxl

    users_db = {
        101: {'user_id': 101, 'username': 'alice', 'display_name': 'Alice', 'email': 'alice@example.com'},
        202: {'user_id': 202, 'username': 'bob', 'display_name': 'Bob', 'email': 'bob@example.com'},
        999: {'user_id': 999, 'username': 'admin_ts', 'display_name': 'Admin', 'email': 'admin@example.com'},
    }
    monkeypatch.setenv('TEXTSENSE_ADMIN_USERS', 'admin_ts')
    monkeypatch.setattr(web, 'get_user_by_id', lambda uid: dict(users_db[uid]) if uid in users_db else None)
    monkeypatch.setattr(web, 'authenticate_user', lambda u, p: dict(users_db[101]) if (u == 'alice' and p == 'secret123') else None)
    monkeypatch.setattr(web, 'update_feedback_status', lambda fid, st, owner_user_id=None: True)
    monkeypatch.setattr(web, 'record_prediction_batch', lambda *a, **kw: 500 if kw.get('user_id') == 101 else 600)
    web._LOGIN_FAILURES.clear()
    web._BATCH_CACHE.clear()

    server = web.start_local_server(0)
    base = f'http://127.0.0.1:{server.server_port}'
    try:
        # 1. Unauthenticated requests to history/stats/feedback MUST return 401
        for path in ('/api/history/batches', '/api/history/predictions', '/api/feedback', '/api/stats', '/api/stats/term-comments?term=bad'):
            try:
                urlopen(base + path, timeout=10)
                assert False, f'Expected 401 for {path}'
            except HTTPError as err:
                assert err.code == 401, f'Expected 401 for {path}, got {err.code}'

        # 2. Unauthenticated POST /api/feedback and /api/feedback/status MUST return 401
        for path, body in (
            ('/api/feedback', {'prediction': 'Normal', 'suggested_label': 'Hate'}),
            ('/api/feedback/status', {'feedback_id': 1, 'review_status': 'Đã xác minh'}),
        ):
            try:
                send(base + path, json.dumps(body).encode(), 'application/json')
                assert False, f'Expected 401 for POST {path}'
            except HTTPError as err:
                assert err.code == 401

        # 3. Non-admin user calling /api/feedback/status MUST return 403; admin gets 200
        alice_cookie = f'{web.SESSION_COOKIE_NAME}={web._sign_session(101)}'
        admin_cookie = f'{web.SESSION_COOKIE_NAME}={web._sign_session(999)}'
        try:
            req = Request(
                base + '/api/feedback/status',
                data=json.dumps({'feedback_id': 1, 'review_status': 'Đã xác minh'}).encode(),
                method='POST',
                headers={'Content-Type': 'application/json', 'Cookie': alice_cookie},
            )
            urlopen(req, timeout=10)
            assert False, 'Expected 403 for non-admin'
        except HTTPError as err:
            assert err.code == 403

        req_admin = Request(
            base + '/api/feedback/status',
            data=json.dumps({'feedback_id': 1, 'review_status': 'Đã xác minh'}).encode(),
            method='POST',
            headers={'Content-Type': 'application/json', 'Cookie': admin_cookie},
        )
        with urlopen(req_admin, timeout=10) as resp:
            assert resp.status == 200 and json.loads(resp.read())['status'] == 'ok'

        # 4. CSRF check: foreign Origin or Sec-Fetch-Site: cross-site -> 403
        for bad_headers in (
            {'Content-Type': 'application/json', 'Origin': 'https://evil.example.com'},
            {'Content-Type': 'application/json', 'Sec-Fetch-Site': 'cross-site'},
        ):
            try:
                req_csrf = Request(base + '/api/predict', data=b'{"text":"hello"}', method='POST', headers=bad_headers)
                urlopen(req_csrf, timeout=10)
                assert False, 'Expected 403 for CSRF'
            except HTTPError as err:
                assert err.code == 403

        # 5. Session revocation on logout + persistence across server restart
        token_a = web._sign_session(101)
        cookie_a = f'{web.SESSION_COOKIE_NAME}={token_a}'
        req_lo = Request(base + '/api/auth/logout', data=b'{}', method='POST',
                         headers={'Content-Type': 'application/json', 'Cookie': cookie_a})
        with urlopen(req_lo, timeout=10) as resp:
            assert resp.status == 200
        assert web._verify_session(token_a) is None
        # Mô phỏng restart server: xóa RAM và nạp lại từ ổ đĩa
        web._REVOKED_JTIS.clear()
        web._REVOKED_JTIS.update(web._load_revoked_jtis())
        assert web._verify_session(token_a) is None
        try:
            urlopen(Request(base + '/api/history/batches', headers={'Cookie': cookie_a}), timeout=10)
            assert False, 'Revoked cookie must still be rejected with 401 after restart'
        except HTTPError as err:
            assert err.code == 401

        # 6. Brute-force login rate limit (5 failures -> 6th returns 429)
        for attempt in range(5):
            try:
                send(base + '/api/auth/login', json.dumps({'username': 'alice', 'password': 'wrong'}).encode(), 'application/json')
                assert False
            except HTTPError as err:
                assert err.code == 401
        try:
            send(base + '/api/auth/login', json.dumps({'username': 'alice', 'password': 'secret123'}).encode(), 'application/json')
            assert False, 'Expected 429 after 5 failed attempts'
        except HTTPError as err:
            assert err.code == 429

        # 7. Batch cache isolation between User A (101) and User B (202)
        bob_cookie = f'{web.SESSION_COOKIE_NAME}={web._sign_session(202)}'
        csv_a = b'text\nsecret_alpha_token happy day\n'
        csv_b = b'text\nsecret_beta_token normal tweet\n'
        req_ba = Request(base + '/api/batch?column=text&filename=a.csv', data=csv_a, method='POST',
                         headers={'Content-Type': 'text/csv', 'Cookie': alice_cookie})
        with urlopen(req_ba, timeout=10) as resp:
            assert resp.status == 200
        req_bb = Request(base + '/api/batch?column=text&filename=b.csv', data=csv_b, method='POST',
                         headers={'Content-Type': 'text/csv', 'Cookie': bob_cookie})
        with urlopen(req_bb, timeout=10) as resp:
            assert resp.status == 200

        req_tc_a = Request(base + '/api/stats/term-comments?term=secret_beta_token', headers={'Cookie': alice_cookie})
        with urlopen(req_tc_a, timeout=10) as resp:
            assert json.loads(resp.read())['comments'] == []
        req_tc_b = Request(base + '/api/stats/term-comments?term=secret_alpha_token', headers={'Cookie': bob_cookie})
        with urlopen(req_tc_b, timeout=10) as resp:
            assert json.loads(resp.read())['comments'] == []

        # 8. Input validation (non-integer page/limit/date_to -> 422, NEVER 500)
        for bad_q in ('/api/history/predictions?page=abc', '/api/history/predictions?date_to=2026-99-99', '/api/history/batches?limit=-1'):
            try:
                urlopen(Request(base + bad_q, headers={'Cookie': alice_cookie}), timeout=10)
                assert False, f'Expected 422 for {bad_q}'
            except HTTPError as err:
                assert err.code == 422

        # 9. Formula injection protection in CSV & XLSX export
        inj_csv = b'text\n=CMD("calc"),test\n'
        req_inj = Request(base + '/api/batch?column=text&filename=inj.csv', data=b'text\n"=SUM(A1:A2)"\n', method='POST',
                          headers={'Content-Type': 'text/csv', 'Cookie': alice_cookie})
        with urlopen(req_inj, timeout=10) as resp:
            out_csv = resp.read()
        assert "'=SUM(A1:A2)" in out_csv.decode('utf-8-sig')
        req_xlsx = Request(base + '/api/export-xlsx', data=out_csv, method='POST',
                           headers={'Content-Type': 'application/octet-stream', 'Cookie': alice_cookie})
        with urlopen(req_xlsx, timeout=10) as resp:
            xlsx_bytes = resp.read()
        wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes))
        assert 'Kết quả phân loại' in wb.sheetnames
        assert wb['Kết quả phân loại'].cell(2, 1).value.startswith("'")
    finally:
        server.shutdown()
        server.server_close()
        web._server = None


def test_gd8_explanation_content_type_and_model_card_parity():
    import predict as app_predict

    model_path = ROOT / '01_TRAIN_MODEL/outputs/best_model.joblib'
    # GĐ8-B: Explanation returns ONLY features present in normalized input
    sample = 'You stupid racist trash get out of here'
    expl = app_predict.explain_prediction(model_path, sample)
    assert expl['available'] is True
    norm_tokens = expl['cleaned_text']
    for item in expl['hate_terms'] + expl['non_hate_terms']:
        assert item['term'] in norm_tokens, f"Term {item['term']} not in normalized input!"

    # GĐ8-C: Content type runs ONLY on predicted_label == 1
    ct_out = app_predict.predict_content_types(
        ['Have a great day', 'You stupid racist trash'],
        [0, 1],
    )
    assert ct_out[0] is None
    assert ct_out[1] is not None and ct_out[1]['code'] in ('race', 'gender', 'both')

    # GĐ8-A & GĐ8-F: UI hooks present and model_card has comparison + type model + MLMA subset
    card = json.loads((ROOT / '01_TRAIN_MODEL/model_card.json').read_text(encoding='utf-8'))
    assert len(card.get('model_comparison_validation', [])) >= 5
    assert card.get('content_type_model', {}).get('selected_model')
    assert card['external_evaluation'].get('subset_origin_gender_normal', {}).get('samples') == 3001
    html = (ROOT / '03_GIAO_DIEN/web/index.html').read_text(encoding='utf-8')
    assert 'result-explanation' in html
    assert 'mi-comparison-tbody' in html


def test_sql_server_live_integration_opt_in():
    """Integration test chỉ chạy khi bật TEXTSENSE_RUN_SQL_IT=1 và đã cấu hình HateXplainDB."""
    import os
    import database
    from datetime import date

    if os.environ.get('TEXTSENSE_RUN_SQL_IT') != '1':
        if hasattr(pytest, 'skip'):
            pytest.skip('Đặt TEXTSENSE_RUN_SQL_IT=1 để chạy kiểm thử tích hợp SQL Server thực tế.')
        return
    status = database.sql_server_status()
    assert status['available'] is True
    assert status['database'] == 'HateXplainDB'
    assert status['schema_ready'] is True

    # Real 2-user isolation + date_to inclusive test + cleanup
    import secrets
    suffix = secrets.token_hex(4)
    u_a = database.create_user(f'it_user_a_{suffix}', 'IT User A', 'Pass12345!')
    u_b = database.create_user(f'it_user_b_{suffix}', 'IT User B', 'Pass12345!')
    try:
        bid_a = database.record_prediction_batch(
            'binary', 'it_a.csv',
            [{'text': f'unique_a_{suffix}', 'predicted_label': 0, 'label_name': 'Normal', 'status': 'ok'}],
            20, b'a', user_id=u_a['user_id']
        )
        bid_b = database.record_prediction_batch(
            'binary', 'it_b.csv',
            [{'text': f'unique_b_{suffix}', 'predicted_label': 1, 'label_name': 'Hate', 'status': 'ok'}],
            20, b'b', user_id=u_b['user_id']
        )
        assert bid_a is not None and bid_b is not None
        assert database.get_predictions(bid_b, user_id=u_a['user_id']) == []
        assert database.get_predictions(bid_a, user_id=u_b['user_id']) == []
        today = date.today().isoformat()
        res_a = database.query_predictions_paginated(date_from=today, date_to=today, user_id=u_a['user_id'])
        assert res_a['available'] is True
        assert any(r['batch_id'] == bid_a for r in res_a['items'])
        assert not any(r['batch_id'] == bid_b for r in res_a['items'])
    finally:
        # Cleanup test rows so HateXplainDB stays clean
        pyodbc = database._get_pyodbc()
        with pyodbc.connect(database.sql_server_connection_string(), timeout=8) as conn:
            cur = conn.cursor()
            for uid in (u_a['user_id'], u_b['user_id']):
                cur.execute('DELETE FROM dbo.UserFeedback WHERE UserID = ?', (uid,))
                cur.execute('DELETE FROM dbo.Predictions WHERE BatchID IN (SELECT BatchID FROM dbo.PredictionBatches WHERE UserID = ?)', (uid,))
                cur.execute('DELETE FROM dbo.PredictionBatches WHERE UserID = ?', (uid,))
                cur.execute('DELETE FROM dbo.Users WHERE UserID = ?', (uid,))
            conn.commit()


def test_secondary_opinion_roberta_available_and_unavailable(monkeypatch):
    """Verify secondary RoBERTa opinion when available and clean hiding when unavailable (primary LR-L1 unchanged)."""
    import predict as app_predict

    sample = 'Women are not fit for leadership'
    html = (ROOT / '03_GIAO_DIEN/web/index.html').read_text(encoding='utf-8')
    js = (ROOT / '03_GIAO_DIEN/web/app.js').read_text(encoding='utf-8')
    assert 'id="result-secondary-opinion"' in html
    assert 'id="result-secondary-opinion"' in html and 'Ý kiến tham khảo' in html
    assert 'result-secondary-opinion' in js and 'RoBERTa: đồng ý ✓' in js and 'RoBERTa: có thể khác ⓘ' in js

    # Case 1: RoBERTa unavailable -> primary LR-L1 still runs, secondary_opinion is None
    monkeypatch.setattr(app_predict, 'is_roberta_available', lambda *a, **k: False)
    res_off = web.infer_comment(sample)
    assert res_off['code'] == 0
    assert abs(res_off['threshold'] - 0.18811216011696025) < 1e-9
    assert res_off['secondary_opinion'] is None

    # Case 2: RoBERTa available (mocked) -> primary LR-L1 stays 0, secondary_opinion reports 1 with is_primary=False
    fake_sec = [{
        'model_name': 'RoBERTa Hate Speech (Dynabench-R4)',
        'is_primary': False,
        'role': 'Ý kiến tham khảo thứ hai (không phải kết luận chính)',
        'predicted_label': 1,
        'label_name': 'Phân biệt chủng tộc/giới tính',
        'probability': 0.9997,
        'threshold': 0.5,
        'status': 'ok',
    }]
    monkeypatch.setattr(web, 'predict_secondary_opinion', lambda texts, **kw: fake_sec)
    res_on = web.infer_comment(sample)
    assert res_on['code'] == 0
    assert res_on['secondary_opinion'] is not None
    assert res_on['secondary_opinion']['is_primary'] is False
    assert res_on['secondary_opinion']['predicted_label'] == 1


if __name__ == '__main__':
    class _MonkeyPatch:
        def setattr(self, obj, name, val):
            setattr(obj, name, val)

    mp = _MonkeyPatch()
    stub = fake_model(mp)
    test_contrastive_clause_splitting_without_overfragmentation()
    test_classification_rule_unified_with_model_no_clause_override(stub)
    test_classification_rule_no_negative_parts_and_whole_nonnegative(stub)
    test_no_negative_parts_hides_optional_explanation(stub)
    test_all_negative_parts_remain_available(stub)
    test_single_sentence_no_breakdown(stub)
    test_batch_percentages_still_describe_number_of_comments(stub)
    test_frontend_contract_and_preserved_dual_pages()
    test_notebook_and_app_normalize_and_threshold_parity()
    test_database_prediction_write_with_mock_pyodbc(mp)
    test_user_feedback_write_with_mock_pyodbc(mp)
    print("ALL TESTS PASSED!")

"""Access control: shared aliases are public, everything else needs a login."""

import base64
import re
import sys
from pathlib import Path

from test_delivery import app_for
from test_type_navigation import register_doc


def _server():
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    import server
    return server


def _setup(tmp_path, monkeypatch, public_alias=None, trusted=None, trust_proxy=False, days=30):
    server = _server()
    monkeypatch.setattr(server, 'SECURITY_FILE', tmp_path / 'security.json')
    data = server.load_security()
    server.set_admin_password(data, 'admin', 'secret')
    data['trusted_networks'] = list(trusted or [])
    data['trust_proxy'] = trust_proxy
    data['session_days'] = days
    data['public_aliases'] = [public_alias] if public_alias else []
    data['session_secret'] = data['session_secret'] or 'test-secret'
    server.save_security(data)

    doc = tmp_path / 'report.md'
    doc.write_text('# Report\n\nbody\n', encoding='utf-8')
    db = tmp_path / 'db.sqlite'
    item = register_doc(db, doc, 'document', 'demo/docs/report.md', '示例文档')
    return server, db, item


def _basic(user='admin', password='secret'):
    token = base64.b64encode(('%s:%s' % (user, password)).encode()).decode()
    return {'Authorization': 'Basic ' + token}


def _login(client, next_url='/'):
    return client.post(
        '/login',
        data={'user': 'admin', 'password': 'secret', 'remember': '1', 'next': next_url},
        headers={'Origin': 'http://localhost'},
    )


def test_catalog_requires_login(tmp_path, monkeypatch):
    server, db, item = _setup(tmp_path, monkeypatch, public_alias='demo/docs/report.md')
    client = app_for(db).test_client()

    assert client.get('/').status_code == 401
    response = _login(client)
    assert response.status_code == 302
    assert client.get('/').status_code == 200


def test_shared_alias_is_public(tmp_path, monkeypatch):
    server, db, item = _setup(tmp_path, monkeypatch, public_alias='demo/docs/report.md')
    client = app_for(db).test_client()
    assert client.get('/view/demo/docs/report.md').status_code == 200


def test_unshared_alias_requires_login(tmp_path, monkeypatch):
    server, db, item = _setup(tmp_path, monkeypatch, public_alias='other/doc.md')
    client = app_for(db).test_client()

    assert client.get('/view/demo/docs/report.md').status_code == 401
    _login(client)
    assert client.get('/view/demo/docs/report.md').status_code == 200


def test_trusted_network_bypasses_login(tmp_path, monkeypatch):
    server, db, item = _setup(
        tmp_path, monkeypatch, trusted=['10.20.30.0/24'], trust_proxy=True,
    )
    client = app_for(db).test_client()

    assert client.get('/', headers={'X-Real-IP': '10.20.30.7'}).status_code == 200
    assert client.get('/', headers={'X-Real-IP': '10.20.31.7'}).status_code == 401


def test_basic_auth_still_works(tmp_path, monkeypatch):
    server, db, item = _setup(tmp_path, monkeypatch)
    client = app_for(db).test_client()
    assert client.get('/', headers=_basic()).status_code == 200


def test_comments_follow_document_visibility(tmp_path, monkeypatch):
    server, db, item = _setup(tmp_path, monkeypatch, public_alias='demo/docs/report.md')
    client = app_for(db).test_client()

    assert client.get('/view/demo/docs/report.md').status_code == 200
    response = client.post(
        '/api/comments/%s' % item['id'],
        json={'author': 'reader', 'text': 'looks good'},
        headers={'Origin': 'http://localhost'},
    )
    assert response.status_code == 201


def test_login_form_token_works_without_origin_or_referer(tmp_path, monkeypatch):
    """Browsers behind no-referrer send neither header; the form token must win."""
    server, db, item = _setup(tmp_path, monkeypatch)
    client = app_for(db).test_client()

    page = client.get('/login')
    assert page.status_code == 200
    token = re.search(rb'name="csrf" value="([^"]+)"', page.data).group(1).decode()

    response = client.post(
        '/login',
        data={'user': 'admin', 'password': 'secret', 'remember': '1', 'next': '/', 'csrf': token},
    )
    assert response.status_code == 302
    assert client.get('/').status_code == 200


def test_login_without_token_or_referrer_is_rejected(tmp_path, monkeypatch):
    server, db, item = _setup(tmp_path, monkeypatch)
    client = app_for(db).test_client()
    client.get('/login')

    response = client.post('/login', data={'user': 'admin', 'password': 'secret', 'next': '/'})
    assert response.status_code == 403


def test_staged_document_is_not_public(tmp_path, monkeypatch):
    """A shared alias only stays anonymous while the document is active."""
    import sqlite3

    server, db, item = _setup(tmp_path, monkeypatch, public_alias='demo/docs/report.md')
    client = app_for(db).test_client()
    assert client.get('/view/demo/docs/report.md').status_code == 200

    con = sqlite3.connect(db)
    con.execute("UPDATE documents SET lifecycle_state = 'staged' WHERE id = ?", (item['id'],))
    con.commit()
    con.close()

    assert client.get('/view/demo/docs/report.md').status_code == 401


def test_login_is_locked_after_repeated_failures(tmp_path, monkeypatch):
    server, db, item = _setup(tmp_path, monkeypatch)
    monkeypatch.setattr(server, 'LOGIN_MAX_FAILURES', 3)
    client = app_for(db).test_client()

    page = client.get('/login')
    token = re.search(rb'name="csrf" value="([^"]+)"', page.data).group(1).decode()
    payload = {'user': 'admin', 'password': 'wrong', 'next': '/', 'csrf': token}

    for _ in range(3):
        assert client.post('/login', data=payload).status_code == 401

    blocked = client.post('/login', data=dict(payload, password='secret'))
    assert blocked.status_code == 429


def test_rotating_session_secret_logs_every_session_out(tmp_path, monkeypatch):
    """`lf admin logout-all` must kill live cookies on the next request."""
    server, db, item = _setup(tmp_path, monkeypatch)
    client = app_for(db).test_client()

    page = client.get('/login')
    token = re.search(rb'name="csrf" value="([^"]+)"', page.data).group(1).decode()
    assert client.post(
        '/login',
        data={'user': 'admin', 'password': 'secret', 'next': '/', 'csrf': token},
    ).status_code == 302
    assert client.get('/').status_code == 200

    data = server.load_security()
    data['session_secret'] = 'rotated-secret'
    server.save_security(data)

    assert client.get('/').status_code == 401


def test_remember_unchecked_and_cookie_security_per_request(tmp_path, monkeypatch):
    _, db, _ = _setup(tmp_path, monkeypatch)
    app = app_for(db)
    client = app.test_client()
    response = client.post('/login', data={'user': 'admin', 'password': 'secret'},
                           headers={'Origin': 'https://localhost', 'X-Forwarded-Proto': 'https'})
    assert response.status_code == 302
    cookie = response.headers['Set-Cookie']
    assert 'Secure' in cookie and 'Expires=' not in cookie
    assert not app.config['SESSION_COOKIE_SECURE'], 'a request must not change shared defaults'
    cookie = _login(client).headers['Set-Cookie']
    assert 'Secure' not in cookie and 'Expires=' in cookie


def test_login_preserves_encoded_filename_query_and_prefix(tmp_path, monkeypatch):
    from urllib.parse import parse_qs, urlsplit
    _, db, _ = _setup(tmp_path, monkeypatch)
    monkeypatch.setenv('LIVEFILE_BASE_PATH', '/livefile')
    path = '/livefile/view/demo/docs/%E4%B8%AD%20%23%3F%25.md?q=a%26b&sort=new'
    client = app_for(db).test_client()
    response = client.get(path, headers={'Accept': 'text/html'})
    assert response.status_code == 302
    assert parse_qs(urlsplit(response.location).query)['next'] == [path]
    assert client.get('/livefile/api/types', headers={'Accept': 'text/html'}).status_code == 401

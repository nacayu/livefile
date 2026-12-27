"""Directory bundle upload: containment, collisions and the same-origin gate."""

import io
from pathlib import Path

from test_delivery import app_for
from test_type_navigation import register_doc


def make_bundle(tmp_path, name='bundle'):
    root = tmp_path / name
    root.mkdir()
    (root / 'a.txt').write_text('hello', encoding='utf-8')
    db = tmp_path / 'db.sqlite'
    item = register_doc(db, root, 'file', 'demo/files/%s' % name, 'Bundle')
    return db, root, item


def upload(client, doc_id, files, subdir=None, origin='http://localhost'):
    data = {'files': files}
    if subdir is not None:
        data['subdir'] = subdir
    headers = {'Origin': origin} if origin else {}
    return client.post(
        '/directory-upload/%s' % doc_id,
        data=data,
        content_type='multipart/form-data',
        headers=headers,
    )


def test_upload_writes_inside_the_bundle(tmp_path):
    db, root, item = make_bundle(tmp_path)
    client = app_for(db).test_client()

    response = upload(client, item['id'], (io.BytesIO(b'new content'), 'note.md'))
    assert response.status_code == 200, response.data
    body = response.get_json()
    assert body['saved'][0]['path'] == 'note.md'
    assert (root / 'note.md').read_bytes() == b'new content'
    assert client.get('/directory-file/%s/note.md' % item['id']).data == b'new content'


def test_upload_into_subdir_creates_it(tmp_path):
    db, root, item = make_bundle(tmp_path)
    client = app_for(db).test_client()

    response = upload(client, item['id'], (io.BytesIO(b'x'), 'deep.txt'), subdir='2026-11/reports')
    assert response.status_code == 200, response.data
    assert (root / '2026-11' / 'reports' / 'deep.txt').read_bytes() == b'x'


def test_upload_rejects_traversal_subdir(tmp_path):
    db, root, item = make_bundle(tmp_path)
    client = app_for(db).test_client()

    response = upload(client, item['id'], (io.BytesIO(b'x'), 'evil.txt'), subdir='../outside')
    assert response.status_code == 400
    assert not (tmp_path / 'outside' / 'evil.txt').exists()


def test_upload_rejects_foreign_origin(tmp_path):
    db, root, item = make_bundle(tmp_path)
    client = app_for(db).test_client()

    response = upload(client, item['id'], (io.BytesIO(b'x'), 'x.txt'), origin=None)
    assert response.status_code == 403


def test_upload_renames_collisions(tmp_path):
    db, root, item = make_bundle(tmp_path)
    client = app_for(db).test_client()

    first = upload(client, item['id'], (io.BytesIO(b'one'), 'a.txt'))
    assert first.status_code == 200
    body = first.get_json()
    assert body['saved'][0]['path'] == 'a-2.txt'
    assert (root / 'a.txt').read_text() == 'hello'
    assert (root / 'a-2.txt').read_bytes() == b'one'


def test_upload_without_files_is_rejected(tmp_path):
    db, root, item = make_bundle(tmp_path)
    client = app_for(db).test_client()

    response = client.post(
        '/directory-upload/%s' % item['id'],
        data={},
        content_type='multipart/form-data',
        headers={'Origin': 'http://localhost'},
    )
    assert response.status_code == 400


def test_upload_strips_path_components_from_names(tmp_path):
    db, root, item = make_bundle(tmp_path)
    client = app_for(db).test_client()

    response = upload(client, item['id'], (io.BytesIO(b'x'), '../../escape.txt'))
    assert response.status_code == 200
    assert (root / 'escape.txt').exists()
    assert not (tmp_path / 'escape.txt').exists()


def test_catalog_exposes_upload_only_for_directory_bundles(tmp_path):
    db, root, bundle = make_bundle(tmp_path)
    plain = tmp_path / 'note.md'
    plain.write_text('# note\n', encoding='utf-8')
    note = register_doc(db, plain, 'document', 'demo/docs/note.md', 'Note')
    client = app_for(db).test_client()

    page = client.get('/?type=file').data.decode('utf-8')
    assert 'id="catalog-upload"' in page
    assert 'id="catalog-target"' in page
    assert 'data-upload-doc="%s"' % bundle['id'] in page
    assert 'data-upload-doc="%s"' % note['id'] not in page
    assert 'href="/directory/%s/%s"' % (bundle['id'], bundle['name']) in page


def test_catalog_upload_creates_a_document(tmp_path, monkeypatch):
    monkeypatch.setenv('LIVEFILE_UPLOAD_DIR', str(tmp_path / 'uploads'))
    db, root, bundle = make_bundle(tmp_path)
    client = app_for(db).test_client()

    response = client.post(
        '/catalog-upload',
        data={'files': (io.BytesIO(b'# hello\n'), 'hello.md')},
        content_type='multipart/form-data',
        headers={'Origin': 'http://localhost'},
    )
    assert response.status_code == 200, response.data
    saved = response.get_json()['saved'][0]
    assert saved['alias'].startswith('uploads/')
    assert saved['type'] == 'document'
    assert client.get('/view/' + saved['alias']).status_code == 200
    assert (tmp_path / 'uploads').exists()


def test_catalog_upload_rejects_foreign_origin(tmp_path, monkeypatch):
    monkeypatch.setenv('LIVEFILE_UPLOAD_DIR', str(tmp_path / 'uploads'))
    db, root, bundle = make_bundle(tmp_path)
    client = app_for(db).test_client()

    response = client.post(
        '/catalog-upload',
        data={'files': (io.BytesIO(b'x'), 'x.txt')},
        content_type='multipart/form-data',
        headers={'Origin': 'http://evil.example'},
    )
    assert response.status_code == 403


def test_catalog_upload_aliases_are_url_safe(tmp_path, monkeypatch):
    monkeypatch.setenv('LIVEFILE_UPLOAD_DIR', str(tmp_path / 'uploads'))
    db, root, bundle = make_bundle(tmp_path)
    client = app_for(db).test_client()

    response = client.post(
        '/catalog-upload',
        data={'files': (io.BytesIO(b'x'), 'my report (final).txt')},
        content_type='multipart/form-data',
        headers={'Origin': 'http://localhost'},
    )
    assert response.status_code == 200, response.data
    alias = response.get_json()['saved'][0]['alias']
    assert ' ' not in alias and '(' not in alias
    assert client.get('/view/' + alias).status_code == 200


# --- resumable upload sessions ------------------------------------------------

def _session(client, name='big.bin', size=10, target=None, type_key=None, subdir=None):
    payload = {'name': name, 'size': size}
    if target:
        payload['target'] = target
    if type_key:
        payload['type'] = type_key
    if subdir:
        payload['subdir'] = subdir
    return client.post('/upload-session', json=payload,
                       headers={'Origin': 'http://localhost'})


def test_session_uploads_in_chunks_and_registers(tmp_path, monkeypatch):
    monkeypatch.setenv('LIVEFILE_UPLOAD_DIR', str(tmp_path / 'uploads'))
    db, root, bundle = make_bundle(tmp_path)
    client = app_for(db).test_client()

    started = _session(client, 'report.md', 10, type_key='document')
    assert started.status_code == 200, started.data
    session_id = started.get_json()['session_id']
    assert started.get_json()['received'] == 0

    first = client.put('/upload-session/%s?offset=0' % session_id, data=b'hello ',
                       headers={'Origin': 'http://localhost'})
    assert first.status_code == 200, first.data
    assert first.get_json()['received'] == 6

    second = client.put('/upload-session/%s?offset=6' % session_id, data=b'world',
                        headers={'Origin': 'http://localhost'})
    assert second.status_code == 200
    assert second.get_json()['complete'] is True

    done = client.post('/upload-session/%s/finish' % session_id,
                       headers={'Origin': 'http://localhost'})
    assert done.status_code == 200, done.data
    saved = done.get_json()['saved'][0]
    assert saved['type'] == 'document'
    assert saved['alias'].startswith('uploads/')
    assert saved['size'] == 11
    assert client.get('/view/' + saved['alias']).status_code == 200


def test_session_resumes_from_what_the_server_has(tmp_path, monkeypatch):
    monkeypatch.setenv('LIVEFILE_UPLOAD_DIR', str(tmp_path / 'uploads'))
    db, root, bundle = make_bundle(tmp_path)
    client = app_for(db).test_client()

    started = _session(client, 'resume.bin', 8).get_json()
    session_id = started['session_id']
    client.put('/upload-session/%s?offset=0' % session_id, data=b'1234',
               headers={'Origin': 'http://localhost'})

    # A fresh page asks to start the same upload again: the server hands back
    # the same session and how many bytes it already has.
    again = _session(client, 'resume.bin', 8).get_json()
    assert again['session_id'] == session_id
    assert again['resumed'] is True
    assert again['received'] == 4

    state = client.get('/upload-session/%s' % session_id).get_json()
    assert state['received'] == 4
    client.put('/upload-session/%s?offset=4' % session_id, data=b'5678',
               headers={'Origin': 'http://localhost'})
    done = client.post('/upload-session/%s/finish' % session_id,
                       headers={'Origin': 'http://localhost'})
    assert done.status_code == 200


def test_session_retry_overwrites_a_chunk_instead_of_duplicating(tmp_path, monkeypatch):
    monkeypatch.setenv('LIVEFILE_UPLOAD_DIR', str(tmp_path / 'uploads'))
    db, root, bundle = make_bundle(tmp_path)
    client = app_for(db).test_client()
    session_id = _session(client, 'retry.bin', 6).get_json()['session_id']

    client.put('/upload-session/%s?offset=0' % session_id, data=b'abcdef',
               headers={'Origin': 'http://localhost'})
    # A client that never saw the reply resends the same range.
    client.put('/upload-session/%s?offset=3' % session_id, data=b'def',
               headers={'Origin': 'http://localhost'})
    state = client.get('/upload-session/%s' % session_id).get_json()
    assert state['received'] == 6
    done = client.post('/upload-session/%s/finish' % session_id,
                       headers={'Origin': 'http://localhost'})
    assert done.status_code == 200
    saved = done.get_json()['saved'][0]
    assert saved['size'] == 6


def test_session_rejects_a_gap_and_a_foreign_origin(tmp_path, monkeypatch):
    monkeypatch.setenv('LIVEFILE_UPLOAD_DIR', str(tmp_path / 'uploads'))
    db, root, bundle = make_bundle(tmp_path)
    client = app_for(db).test_client()
    session_id = _session(client, 'gap.bin', 8).get_json()['session_id']

    gap = client.put('/upload-session/%s?offset=4' % session_id, data=b'xxxx',
                     headers={'Origin': 'http://localhost'})
    assert gap.status_code == 409

    foreign = client.put('/upload-session/%s?offset=0' % session_id, data=b'xxxx',
                         headers={'Origin': 'http://evil.example'})
    assert foreign.status_code == 403


def test_session_into_a_bundle_subdir(tmp_path, monkeypatch):
    monkeypatch.setenv('LIVEFILE_UPLOAD_DIR', str(tmp_path / 'uploads'))
    db, root, bundle = make_bundle(tmp_path)
    client = app_for(db).test_client()
    session_id = _session(client, 'chunk.csv', 3, target=bundle['id'],
                          subdir='2026-11').get_json()['session_id']
    client.put('/upload-session/%s?offset=0' % session_id, data=b'a,b',
               headers={'Origin': 'http://localhost'})
    done = client.post('/upload-session/%s/finish' % session_id,
                       headers={'Origin': 'http://localhost'})
    assert done.status_code == 200
    saved = done.get_json()['saved'][0]
    assert saved['path'] == '2026-11/chunk.csv'
    assert (root / '2026-11' / 'chunk.csv').read_bytes() == b'a,b'


def test_session_cancel_removes_the_partial_file(tmp_path, monkeypatch):
    monkeypatch.setenv('LIVEFILE_UPLOAD_DIR', str(tmp_path / 'uploads'))
    db, root, bundle = make_bundle(tmp_path)
    client = app_for(db).test_client()
    session_id = _session(client, 'cancel.bin', 5).get_json()['session_id']
    client.put('/upload-session/%s?offset=0' % session_id, data=b'ab',
               headers={'Origin': 'http://localhost'})
    cancelled = client.delete('/upload-session/%s' % session_id,
                              headers={'Origin': 'http://localhost'})
    assert cancelled.status_code == 200
    assert client.get('/upload-session/%s' % session_id).status_code == 404


def test_catalog_upload_accepts_an_explicit_type(tmp_path, monkeypatch):
    monkeypatch.setenv('LIVEFILE_UPLOAD_DIR', str(tmp_path / 'uploads'))
    db, root, bundle = make_bundle(tmp_path)
    client = app_for(db).test_client()
    response = client.post(
        '/catalog-upload',
        data={'files': (io.BytesIO(b'# req\n'), 'req.md'), 'type': 'requirement'},
        content_type='multipart/form-data',
        headers={'Origin': 'http://localhost'},
    )
    assert response.status_code == 200, response.data
    assert response.get_json()['saved'][0]['type'] == 'requirement'

from pathlib import Path
import json
import logging
import os
import sqlite3
import subprocess

import pytest

import previews
from server import connect, register_alias
from test_delivery import app_for, publish
from previews import available_map


PNG = b'\x89PNG\r\n\x1a\n' + b'0' * 32
LF = Path(__file__).resolve().parents[1] / 'deploy' / 'lf'


def _doc(db, source):
    with connect(db) as connection:
        connection.execute(
            'insert into documents(id,path,name) values(?,?,?)',
            ('doc1', str(source), source.name),
        )
    return {'id': 'doc1', 'path': str(source), 'name': source.name}


def _add_doc(db, doc_id, source):
    with connect(db) as connection:
        connection.execute(
            'insert into documents(id,path,name) values(?,?,?)',
            (doc_id, str(source), source.name),
        )
    return {'id': doc_id, 'path': str(source), 'name': source.name}


def _add_preview(db, item, source, image):
    stat = Path(source).stat()
    with sqlite3.connect(db) as connection:
        connection.execute(
            'insert into previews(document_id,source_mtime_ns,source_size,image_path,status,error,updated_at) '
            'values(?,?,?,?,?,?,?)',
            (item['id'], stat.st_mtime_ns, stat.st_size, str(image), 'ready', None, '2026-11-09T00:00:00Z'),
        )


def test_preview_is_served_and_invalidated_when_source_changes(tmp_path):
    source = tmp_path / 'doc.md'
    source.write_text('# Doc\n\nbody', encoding='utf-8')
    db = tmp_path / 'db.sqlite'
    item = publish(db, source)
    register_alias(db, 'demo/doc.md', item['id'], 'Doc', 'Demo', 'Guide')
    image = tmp_path / 'thumb.png'
    image.write_bytes(b'\x89PNG\r\n\x1a\n' + b'0' * 64)
    _add_preview(db, item, source, image)

    with connect(db) as connection:
        assert available_map(connection).get(item['id']) is True

    client = app_for(db).test_client()
    catalog = client.get('/')
    assert catalog.status_code == 200
    assert b'class="thumb"' in catalog.data
    assert (b'/thumb/' + item['id'].encode()) in catalog.data

    thumb = client.get('/thumb/' + item['id'])
    assert thumb.status_code == 200
    assert thumb.mimetype == 'image/png'
    assert 'max-age=3600' in thumb.headers['Cache-Control']

    source.write_text('# Doc changed\n\nmore body', encoding='utf-8')
    with connect(db) as connection:
        assert available_map(connection).get(item['id']) is not True
    assert client.get('/thumb/' + item['id']).status_code == 404
    assert b'thumb placeholder' in client.get('/').data


def test_catalog_without_preview_uses_placeholder(tmp_path):
    source = tmp_path / 'doc.md'
    source.write_text('# Doc', encoding='utf-8')
    db = tmp_path / 'db.sqlite'
    item = publish(db, source)
    register_alias(db, 'demo/doc.md', item['id'], 'Doc', 'Demo', 'Guide')
    page = app_for(db).test_client().get('/')
    assert page.status_code == 200
    assert b'thumb placeholder' in page.data


def test_markdown_generate_uses_browser_render(tmp_path, monkeypatch):
    source = tmp_path / 'doc.md'
    source.write_text('# Doc\n\nbody', encoding='utf-8')
    db = tmp_path / 'db.sqlite'
    doc = _doc(db, source)
    calls = []

    def fake_shot(url, output):
        # The system temp folder may be mounted on a different filesystem.
        assert previews.preview_dir(db) in output.parents
        calls.append(url)
        Path(output).write_bytes(PNG)

    monkeypatch.setattr(previews, '_chrome_shot', fake_shot)
    status = previews._generate(db, 'http://127.0.0.1:5191', doc)
    assert status == 'ready'
    assert calls == ['http://127.0.0.1:5191/render/doc1/doc.md']
    assert previews.image_for(db, 'doc1').is_file()


def test_build_one_skips_fresh_cache(tmp_path, monkeypatch):
    source = tmp_path / 'doc.md'
    source.write_text('# Doc', encoding='utf-8')
    db = tmp_path / 'db.sqlite'
    doc = _doc(db, source)
    image = previews.image_for(db, 'doc1')
    image.write_bytes(PNG)
    stat = source.stat()
    with connect(db) as connection:
        connection.execute(
            'insert into previews(document_id,source_mtime_ns,source_size,image_path,status,error,updated_at) '
            'values(?,?,?,?,?,?,?)',
            ('doc1', stat.st_mtime_ns, stat.st_size, str(image), 'ready', None, '2026-11-09T00:00:00Z'),
        )
    monkeypatch.setattr(
        previews, '_generate',
        lambda *args, **kwargs: pytest.fail('fresh cache must not regenerate'),
    )
    with connect(db) as connection:
        action, detail = previews.build_one(connection, db, 'http://127.0.0.1:5191', doc)
    assert action == 'skip'
    assert detail == str(image)


def test_build_one_rebuilds_when_source_changes(tmp_path, monkeypatch):
    source = tmp_path / 'doc.md'
    source.write_text('# Doc', encoding='utf-8')
    db = tmp_path / 'db.sqlite'
    doc = _doc(db, source)
    image = previews.image_for(db, 'doc1')
    image.write_bytes(PNG)
    with connect(db) as connection:
        connection.execute(
            'insert into previews(document_id,source_mtime_ns,source_size,image_path,status,error,updated_at) '
            'values(?,?,?,?,?,?,?)',
            ('doc1', 1, 1, str(image), 'ready', None, '2026-11-09T00:00:00Z'),
        )
    calls = []

    def fake_generate(db_path, base_url, document):
        calls.append(document['id'])
        return 'ready'

    monkeypatch.setattr(previews, '_generate', fake_generate)
    with connect(db) as connection:
        action, _ = previews.build_one(connection, db, 'http://127.0.0.1:5191', doc)
        row = connection.execute(
            'select source_mtime_ns, source_size, status from previews where document_id=?',
            ('doc1',),
        ).fetchone()
    stat = source.stat()
    assert action == 'ready'
    assert calls == ['doc1']
    assert row['source_mtime_ns'] == stat.st_mtime_ns
    assert row['source_size'] == stat.st_size
    assert row['status'] == 'ready'


def test_missing_orders_uncached_documents_by_name_and_honours_limit(tmp_path):
    db = tmp_path / 'db.sqlite'
    for doc_id, name in (('a', 'zeta.md'), ('b', 'alpha.md'), ('c', 'mid.md')):
        source = tmp_path / name
        source.write_text('# ' + name, encoding='utf-8')
        _add_doc(db, doc_id, source)

    assert previews.missing(db) == ['b', 'c', 'a']
    assert previews.missing(db) == ['b', 'c', 'a']
    assert previews.missing(db, limit=2) == ['b', 'c']
    assert previews.missing(db, limit=0) == []


def test_missing_reports_stale_previews_and_lost_images(tmp_path):
    db = tmp_path / 'db.sqlite'
    source = tmp_path / 'doc.md'
    source.write_text('# Doc', encoding='utf-8')
    _add_doc(db, 'doc1', source)
    image = previews.image_for(db, 'doc1')
    image.write_bytes(PNG)
    _add_preview(db, {'id': 'doc1'}, source, image)
    assert previews.missing(db) == []

    with sqlite3.connect(db) as connection:
        connection.execute(
            "update previews set source_mtime_ns=0 where document_id='doc1'")
    assert previews.missing(db) == ['doc1']

    stat = source.stat()
    with sqlite3.connect(db) as connection:
        connection.execute(
            'update previews set source_mtime_ns=?, source_size=? where document_id=?',
            (stat.st_mtime_ns, stat.st_size, 'doc1'),
        )
    assert previews.missing(db) == []

    image.unlink()
    assert previews.missing(db) == ['doc1']

    image.write_bytes(PNG)
    with sqlite3.connect(db) as connection:
        connection.execute(
            "update previews set status='error' where document_id='doc1'")
    assert previews.missing(db) == ['doc1']


def test_build_many_continues_after_failures(tmp_path, monkeypatch):
    db = tmp_path / 'db.sqlite'
    docs = {}
    for doc_id, name in (
        ('ok1', 'a.md'), ('bad', 'b.md'), ('ok2', 'c.md'),
        ('skip', 'd.md'), ('raw', 'e.zip'),
    ):
        source = tmp_path / name
        if name.endswith('.zip'):
            source.write_bytes(b'PK\x03\x04')
        else:
            source.write_text('# ' + name, encoding='utf-8')
        docs[doc_id] = _add_doc(db, doc_id, source)

    skip_image = previews.image_for(db, 'skip')
    skip_image.write_bytes(PNG)
    _add_preview(db, docs['skip'], Path(docs['skip']['path']), skip_image)

    def fake_generate(db_path, base_url, document):
        if document['id'] == 'bad':
            raise RuntimeError('shot failed')
        if document['id'] == 'raw':
            return 'unsupported'
        previews.image_for(db_path, document['id']).write_bytes(PNG)
        return 'ready'

    monkeypatch.setattr(previews, '_generate', fake_generate)
    report = previews.build_many(
        db, 'http://127.0.0.1:5191',
        ['ok1', 'bad', 'missing', 'ok2', 'skip', 'raw'],
    )

    assert report['ready'] == 2
    assert report['skip'] == 1
    assert report['unsupported'] == 1
    assert report['error'] == 2
    assert [item['id'] for item in report['failed']] == ['bad', 'missing']
    assert 'shot failed' in report['failed'][0]['error']
    assert 'not found' in report['failed'][1]['error']


def test_build_for_document_unknown_id_returns_error(tmp_path):
    db = tmp_path / 'db.sqlite'
    connect(db).close()
    action, detail = previews.build_for_document(
        db, 'http://127.0.0.1:5191', 'missing')
    assert action == 'error'
    assert 'not found' in detail


def test_preview_subprocess_env_drops_unrelated_secrets(monkeypatch):
    monkeypatch.setenv('OPENAI_API_KEY', 'api-secret')
    monkeypatch.setenv('AWS_SECRET_ACCESS_KEY', 'aws-secret')
    captured = {}

    def fake_run(command, **kwargs):
        captured['env'] = kwargs.get('env')
        return subprocess.CompletedProcess(command, 0, '', '')

    monkeypatch.setattr(previews.subprocess, 'run', fake_run)
    previews._run(['/bin/true'])
    env = captured['env']
    assert env['PATH'] == os.environ['PATH']
    assert env['HOME']
    for key in ('OPENAI_API_KEY', 'AWS_SECRET_ACCESS_KEY'):
        assert key not in env


# --- Rendered proxy configuration: private file ---

def _render_proxy_config(directory, base_path=None):
    env = os.environ.copy()
    env.update({
        'LIVEFILE_CONFIG_DIR': str(Path(directory) / 'config'),
        'LIVEFILE_PROXY_DIR': str(Path(directory) / 'proxy'),
        'LIVEFILE_SERVER_DIR': str(LF.parents[1]),
    })
    env.pop('LIVEFILE_BASE_PATH', None)
    if base_path:
        env['LIVEFILE_BASE_PATH'] = base_path
    result = subprocess.run(
        ['bash', str(LF), 'proxy', 'config'],
        capture_output=True, text=True, env=env, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
    return Path(result.stdout.strip())


def _location_blocks(text):
    blocks, current = [], None
    for line in text.splitlines():
        if line.startswith('        location '):
            current = [line]
        elif current is not None:
            current.append(line)
            if line.startswith('        }'):
                blocks.append('\n'.join(current))
                current = None
    return blocks


def test_rendered_proxy_config_is_private_and_clean(tmp_path):
    for name, base in (('root', None), ('mount', '/livefile')):
        conf = _render_proxy_config(tmp_path / name, base_path=base)
        assert oct(conf.stat().st_mode & 0o777) == '0o600', name
        text = conf.read_text(encoding='utf-8')
        proxy_blocks = [block for block in _location_blocks(text)
                        if 'proxy_pass' in block]
        assert proxy_blocks, name
        assert 'proxy_pass' in text, name


def test_deploy_proxy_config_check_passes(tmp_path):
    env = os.environ.copy()
    env.update({
        'LIVEFILE_CONFIG_DIR': str(tmp_path / 'config'),
        'LIVEFILE_PROXY_DIR': str(tmp_path / 'proxy'),
    })
    for key in ('LIVEFILE_BASE_PATH',):
        env.pop(key, None)
    result = subprocess.run(
        ['bash', str(LF), 'proxy', 'check-config'],
        capture_output=True, text=True, env=env, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'proxy config check: ok' in result.stdout


def test_worker_cycle_builds_only_missing_previews(tmp_path, monkeypatch):
    calls = {}

    monkeypatch.setattr(previews, 'missing', lambda db_path, limit=None, **kwargs: ['a', 'b'][:limit])
    monkeypatch.setattr(previews, 'build_many',
                        lambda db_path, base_url, ids, force=False: calls.setdefault('ids', list(ids)) and
                        {'ready': len(ids), 'skip': 0, 'error': 0, 'unsupported': 0, 'failed': []})
    report = previews.worker_cycle(tmp_path / 'db.sqlite', 'http://127.0.0.1:5191', batch=5)
    assert calls['ids'] == ['a', 'b']
    assert report['ready'] == 2

    monkeypatch.setattr(previews, 'missing', lambda db_path, limit=None, **kwargs: [])
    quiet = previews.worker_cycle(tmp_path / 'db.sqlite', 'http://127.0.0.1:5191')
    assert quiet == {'ready': 0, 'skip': 0, 'error': 0, 'unsupported': 0, 'failed': []}


def test_worker_loop_survives_failures_and_stops(tmp_path, monkeypatch):
    import threading
    seen = []
    stop = threading.Event()

    def boom(db_path, base_url, batch=5):
        seen.append(batch)
        stop.set()
        raise RuntimeError('capture failed')

    monkeypatch.setattr(previews, 'worker_cycle', boom)
    previews.worker_loop(tmp_path / 'db.sqlite', 'http://127.0.0.1:5191',
                         interval=0.01, batch=3, stop=stop, log=lambda message, *rest: seen.append(message))
    assert seen[0] == 3
    assert any('preview worker failed' in str(item) for item in seen)


def test_missing_skips_unreadable_sources_and_recent_failures(tmp_path):
    from datetime import datetime, timezone
    db = tmp_path / 'db.sqlite'
    gone = tmp_path / 'gone.md'
    gone.write_text('# Gone\n', encoding='utf-8')
    fresh = tmp_path / 'fresh.md'
    fresh.write_text('# Fresh\n', encoding='utf-8')
    _add_doc(db, 'gone', gone)
    _add_doc(db, 'fresh', fresh)
    gone.unlink()
    with sqlite3.connect(db) as connection:
        connection.execute(
            'INSERT OR REPLACE INTO previews(document_id, source_mtime_ns, source_size, '
            'image_path, status, error, updated_at) VALUES (?, 0, 0, NULL, ?, ?, ?)',
            ('fresh', 'error', 'boom', datetime.now(timezone.utc).isoformat()),
        )
    assert sorted(previews.missing(db)) == ['fresh', 'gone']
    assert previews.missing(db, skip_unreadable=True) == ['fresh']
    assert previews.missing(db, skip_unreadable=True, retry_after=3600) == []

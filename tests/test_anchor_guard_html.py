import json
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import server  # noqa: E402
from scripts.anchor_guard import rendered_body  # noqa: E402

SCRIPT = ROOT / 'scripts/anchor_guard.py'


def _commented_html(tmp_path):
    source = tmp_path / 'report.html'
    source.write_text('''<!doctype html><html><head><style>.x{color:red}</style></head><body>
<h1>交付报告</h1><p>修改前保留这句事实。</p>
<svg viewBox="0 0 200 80" role="img" aria-label="流程"><text x="10" y="40">图内文字可以评论</text></svg>
</body></html>''', encoding='utf-8')
    db = tmp_path / 'test.sqlite3'
    item = server.register(db, source)
    body = rendered_body(str(source))
    exact = '图内文字可以评论'
    pos = body.index(exact)
    anchor = {'version': 2, 'exact': exact, 'prefix': body[max(0, pos - 64):pos],
              'suffix': body[pos + len(exact):pos + len(exact) + 64]}
    with sqlite3.connect(db) as conn:
        conn.execute('INSERT INTO comments(document_id, author, text, anchor, source_hash, created_at) '
                     "VALUES (?, 'reader@example.com', '请调整图内文字', ?, ?, '2026-12-18')",
                     (item['id'], json.dumps(anchor), __import__('hashlib').sha256(source.read_bytes()).hexdigest()))
    return db, item, source


def test_html_guard_uses_real_svg_text_not_markdown_conversion(tmp_path):
    db, item, source = _commented_html(tmp_path)
    result = subprocess.run([sys.executable, str(SCRIPT), str(source), '--doc', item['id'], '--db', str(db), '--json'],
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr + result.stdout
    assert json.loads(result.stdout.splitlines()[0])['by_status'] == {'ok': [1]}


def test_html_guard_fails_before_a_rewrite_loses_svg_anchor(tmp_path):
    db, item, source = _commented_html(tmp_path)
    source.write_text(source.read_text().replace('图内文字可以评论', '完全不同的文字'), encoding='utf-8')
    result = subprocess.run([sys.executable, str(SCRIPT), str(source), '--doc', item['id'], '--db', str(db), '--json'],
                            capture_output=True, text=True)
    assert result.returncode == 1
    assert json.loads(result.stdout.splitlines()[0])['unwaived'] == [1]


def test_html_guard_keeps_the_original_file_untouched(tmp_path):
    db, item, source = _commented_html(tmp_path)
    before = source.read_bytes()
    result = subprocess.run([sys.executable, str(SCRIPT), str(source), '--doc', item['id'], '--db', str(db)],
                            capture_output=True, text=True)
    assert result.returncode == 0
    assert source.read_bytes() == before

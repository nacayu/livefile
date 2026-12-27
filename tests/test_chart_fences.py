import json
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from bs4 import BeautifulSoup

from test_delivery import app_for, publish


CLI = Path(__file__).resolve().parents[1] / 'skills/livefile/scripts/chart.py'
SPEC = {'type': 'line', 'title': '门店 <A>', 'labels': ['东', '西'], 'link': 'review',
        'series': [{'name': '订单', 'values': [5, 7]}]}
FENCE = '```lf-chart\n' + json.dumps(SPEC, ensure_ascii=False) + '\n```\n'


def run(*args):
    return subprocess.run([sys.executable, CLI, *args], text=True, capture_output=True)


def test_chart_in_sandbox_preserves_source_and_links(tmp_path):
    path = tmp_path / 'demo.md'
    path.write_text(FENCE + '\n<h2 id="review">评审</h2>')
    db = tmp_path / 'db.sqlite'
    item = publish(db, path)
    client = app_for(db).test_client()
    assert client.get(urlsplit(item['raw_url']).path).data == path.read_bytes()
    response = client.get(f"/render/{item['id']}/demo.md")
    assert response.status_code == 200
    assert 'allow-scripts' not in response.headers['Content-Security-Policy']
    soup = BeautifulSoup(response.data, 'html.parser', from_encoding='utf-8')
    assert not soup.find('script')
    fig = soup.select_one('figure.lf-chart')
    assert fig and fig.figcaption.get_text() == SPEC['title']
    assert fig.select_one('button[data-lf-legend]')
    assert len(fig.select('[data-lf-tip]')) == 2
    assert fig.select_one('a.lf-chart-link')['href'] == '#review'
    assert soup.select_one('h2#review')
    view = client.get(f"/view/{item['id']}/demo.md")
    assert view.status_code == 200
    assert view.data.index(b'chart-ui.js') < view.data.index(b'view.js')


def test_invalid_chart_retains_escaped_source_and_valid_neighbors(tmp_path):
    import rich_markdown

    md = tmp_path / 'charts.md'
    md.write_text('```lf-chart\n<script>wrong</script>\n```\n\n' + FENCE)
    soup = BeautifulSoup(rich_markdown.render(md.read_text()), 'html.parser')
    assert soup.select_one('figure.lf-chart')
    assert not soup.find('script')
    assert '<script>wrong</script>' in soup.select_one('.lf-chart-fallback code').get_text()
    result = run('check', md)
    assert result.returncode == 2 and 'JSON' in result.stderr


def test_cli_json_and_check_ignore_literal_examples(tmp_path):
    data = tmp_path / 'source.json'
    data.write_text(json.dumps(SPEC))
    result = run('render', data)
    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith('```lf-chart\n')
    assert json.loads(result.stdout.split('```')[1].split('\n', 1)[1]) == SPEC
    assert run('render', data, '--type', 'bar').returncode == 2
    md = tmp_path / 'literal.md'
    example = '````markdown\n```lf-chart\nbad\n```\n````\n\n'
    md.write_text(example)
    assert run('check', md).returncode == 2
    md.write_text(example + result.stdout + '\n' + FENCE)
    valid = run('check', md)
    assert valid.returncode == 0 and '2' in valid.stdout


def test_csv_groups_by_first_appearance_and_reorders_each_series(tmp_path):
    data = tmp_path / 'source.csv'
    data.write_text('\ufefflabel,series,value,low,high\n"东,门",A,2,1,3\n西,B,4,3,5\n'
                    '西,A,3,2,4\n"东,门",B,1,0,2\n')
    md = tmp_path / 'output.md'
    args = ('render', data, '--type', 'bar', '--title', '取餐', '--baseline', '2.5', '--unit', '%')
    result = run(*args, '--output', md)
    assert result.returncode == 0, result.stderr
    spec = json.loads(md.read_text().split('```')[1].split('\n', 1)[1])
    assert spec['labels'] == ['东,门', '西']
    assert spec['series'][1] == {'name': 'B', 'values': [1, 4], 'low': [0, 3], 'high': [2, 5]}
    assert spec['baseline'] == 2.5 and spec['unit'] == '%'
    assert run(*args, '--output', data).returncode == 2
    assert data.read_text().startswith('\ufefflabel')


@pytest.mark.parametrize('rows', [
    'A,x,1\nA,x,2', 'A,x,1\nB,y,2', 'A,x,nan', 'A,x,', 'A,x,3,4', 'A,x,1e-999', 'A,x,9e999999999',
])
def test_cli_bad_csv_leaves_destination_untouched(tmp_path, rows):
    data, dest = tmp_path / 'bad.csv', tmp_path / 'draft.md'
    data.write_text('label,series,value\n' + rows)
    dest.write_text('保留草稿')
    result = run('render', data, '--title', '示例', '--type', 'line', '--output', dest)
    assert result.returncode == 2 and result.stderr and 'Traceback' not in result.stderr
    assert dest.read_text() == '保留草稿'


def test_csv_without_intervals_never_overwrites_existing_markdown(tmp_path):
    data, dest = tmp_path / 'points.csv', tmp_path / 'draft.md'
    data.write_text('label,series,value\nA,x,0\nB,x,-1')
    args = ('render', data, '--title', '增量', '--type', 'line', '--output', dest)
    assert run(*args).returncode == 0
    assert json.loads(dest.read_text().splitlines()[1])['series'] == [{'name': 'x', 'values': [0, -1]}]
    dest.write_text('现有文档')
    assert run(*args).returncode == 2
    assert dest.read_text() == '现有文档'

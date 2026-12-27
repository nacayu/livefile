import json
import re
import subprocess
import sys
from pathlib import Path
from xml.etree import ElementTree

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'skills/livefile/scripts/diagram_templates.py'
sys.path.insert(0, str(SCRIPT.parent))
import diagram_templates as dt  # noqa: E402


def architecture():
    return {
        'template': 'architecture',
        'title': '文档生成与交付',
        'description': '内容层负责语义，渲染层负责图形，交付层负责检查与发布。',
        'caption': '先看四层职责，再看内容到交付的依赖。',
        'planes': [
            {'name': '内容层', 'nodes': [{'id': 'intent', 'label': '读者目标', 'kind': 'input'},
                                      {'id': 'facts', 'label': '事实与证据'}]},
            {'name': '表达层', 'nodes': [{'id': 'template', 'label': '模板选择'},
                                      {'id': 'diagram', 'label': '图形生成'}]},
            {'name': '交付层', 'nodes': [{'id': 'check', 'label': '发布前检查', 'kind': 'gate'},
                                      {'id': 'livefile', 'label': 'Livefile', 'kind': 'success'}]},
        ],
        'edges': [{'from': 'intent', 'to': 'template'}, {'from': 'facts', 'to': 'diagram'},
                  {'from': 'diagram', 'to': 'check'}, {'from': 'check', 'to': 'livefile'}],
    }


def learning_loop():
    return {
        'template': 'learning-loop',
        'title': '从反馈到文档修订',
        'stages': [
            {'id': 'draft', 'label': '起草文档', 'kind': 'input'},
            {'id': 'render', 'label': '生成预览'},
            {'id': 'review', 'label': '读者评审', 'kind': 'gate'},
            {'id': 'revise', 'label': '修订与复验', 'kind': 'success'},
        ],
        'feedback': {'from': 'revise', 'to': 'draft', 'label': '保留评论并进入下一轮'},
    }


def tensor_lineage():
    return {
        'template': 'tensor-lineage',
        'title': '生成文档时的信息形状',
        'description': '这个示例只演示形状标注方法，不是模型张量实测。',
        'evidence': 'illustrative',
        'dimensions': ['内容', '坐标'],
        'stages': [
            {'id': 'input', 'label': '语义输入', 'operation': '用户事实', 'dimensions[0]': '节点与关系', 'dimensions[1]': '未布局'},
            {'id': 'layout', 'label': '模板布局', 'operation': '选择坐标', 'dimensions[0]': '节点与关系', 'dimensions[1]': 'x / y / w / h'},
            {'id': 'output', 'label': '矢量输出', 'operation': '内联 SVG', 'kind': 'success', 'dimensions[0]': '文本与路径', 'dimensions[1]': 'viewBox'},
        ],
    }


@pytest.mark.parametrize('data,label', [(architecture(), '架构'), (learning_loop(), '闭环'), (tensor_lineage(), '张量')])
def test_generators_produce_accessible_valid_fragments(data, label):
    fragment = dt.generate(data)
    assert fragment.count('<svg') == 1
    assert fragment.count('<figure') == 1
    assert '<title' in fragment and '<desc' in fragment
    assert 'role="img"' in fragment and 'tabindex="0"' in fragment
    assert '可横向滚动' in fragment
    assert dt.check_fragment(fragment)['valid']
    start = fragment.index('<svg')
    end = fragment.rindex('</svg>') + 6
    ElementTree.fromstring(fragment[start:end])
    assert '<script' not in fragment
    assert label in ('架构', '闭环', '张量')


def test_architecture_rejects_bad_ids_and_dangling_edges():
    data = architecture()
    data['planes'][0]['nodes'][0]['id'] = 'Bad ID'
    with pytest.raises(dt.DiagramInputError):
        dt.generate(data)
    data = architecture()
    data['edges'][0]['to'] = 'not-declared'
    with pytest.raises(dt.DiagramInputError, match='unknown node'):
        dt.generate(data)


def test_labels_fail_instead_of_being_silently_truncated():
    data = learning_loop()
    data['stages'][0]['label'] = '非常长的节点标签' * 20
    with pytest.raises(dt.DiagramInputError):
        dt.generate(data)


def test_unverified_values_cannot_be_presented_as_measurements_by_default():
    fragment = dt.generate(learning_loop())
    assert '设计示意：不证明实现或效果' in fragment
    assert '实测内容' not in fragment


def test_cli_list_and_render_use_the_same_catalog(tmp_path):
    listed = subprocess.run([sys.executable, str(SCRIPT), 'list'], capture_output=True, text=True)
    assert listed.returncode == 0, listed.stderr
    payload = json.loads(listed.stdout)
    assert len(payload['result']) == 21
    sources = {item['id']: item['source'] for item in payload['result']}
    assert sources['bar-comparison'] == 'mermaid/bar-comparison.mmd'
    charts = {item['id']: item['source'] for item in payload['result'] if item['engine'] == 'lf-chart'}
    assert charts == {'line-band': 'charts/line-band.json', 'bar-errors': 'charts/bar-errors.csv'}
    source = tmp_path / 'diagram.yml'
    source.write_text(__import__('yaml').safe_dump(learning_loop(), allow_unicode=True), encoding='utf-8')
    output = tmp_path / 'figure.html'
    rendered = subprocess.run([sys.executable, str(SCRIPT), 'render', str(source), '--output', str(output)],
                              capture_output=True, text=True)
    assert rendered.returncode == 0, rendered.stderr
    assert json.loads(rendered.stdout)['result']['output'] == str(output)
    assert output.is_file() and output.read_text().count('<svg') == 1


def test_chart_workshop_uses_the_catalog_inputs():
    script = SCRIPT.with_name('chart.py')
    sources = {item['id']: dt.CATALOG.parent / item['source'] for item in dt.catalog()}
    example = (ROOT / 'examples/chart-workshop.md').read_text(encoding='utf-8')
    fences = re.findall(r'^```lf-chart\n(.*?)\n```$', example, re.M | re.S)
    assert len(fences) == 2
    inputs = [
        [sources['line-band']],
        [sources['bar-errors'], '--type', 'bar', '--title', '第六周各店迟取率', '--unit', '%', '--link', 'review'],
    ]
    for source, args in zip(fences, inputs):
        output = subprocess.check_output([sys.executable, script, 'render', *args], text=True)
        rendered = re.fullmatch(r'```lf-chart\n(.*?)\n```', output.strip(), re.S)
        expected = json.loads(source)
        assert rendered and json.loads(rendered[1]) == expected
        assert example.count(f'id="{expected["link"]}"') == 1


def test_multiple_instances_have_unique_ids_and_can_be_replaced_in_html():
    first = dt.generate(learning_loop(), marker='review-loop')
    second = dt.generate(learning_loop(), marker='publish-loop')
    assert 'id="review-loop-title"' in first
    assert 'id="publish-loop-title"' in second
    assert 'url(#review-loop-arrow)' in first
    assert 'url(#publish-loop-arrow)' in second
    document = '<!doctype html><html><body>' + first + second + '</body></html>'
    changed = learning_loop()
    changed['title'] = '修订后的反馈流程'
    fragment = dt.generate(changed, marker='review-loop')
    updated = dt.replace_figure(document, fragment, 'review-loop')
    assert updated.count('修订后的反馈流程') >= 1
    assert updated.count('id="publish-loop-title"') == 1
    assert '从反馈到文档修订' not in updated.split('id="review-loop"', 1)[1].split('id="publish-loop"', 1)[0]


def test_cli_invalid_input_does_not_write_an_output(tmp_path):
    output = tmp_path / 'not-created.html'
    result = subprocess.run([sys.executable, str(SCRIPT), 'render', '-', '--output', str(output)],
                            input='template: nope', capture_output=True, text=True)
    assert result.returncode == 2
    assert not output.exists()
    assert json.loads(result.stderr)['ok'] is False

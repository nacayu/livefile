import json

import pytest
from bs4 import BeautifulSoup

import data_charts


def chart(**changes):
    return {
        'type': 'line', 'title': '召回率', 'labels': ['甲', '乙'], 'unit': '%',
        'series': [{'name': '候选', 'values': [91, 92], 'low': [90, 91], 'high': [92, 94]}],
        **changes,
    }


def test_validated_spec_is_reusable_json():
    spec = chart(baseline=90, link='review-1')
    assert data_charts.parse(json.dumps(spec)) == spec


@pytest.mark.parametrize('invalid, field', [
    ({'type': 'other'}, 'type'),
    ({'title': ''}, 'title'),
    ({'title': '第一行\u2028第二行'}, '单行'),
    ({'title': '\ud800'}, 'title'),
    ({'unit': '元' * 13}, 'unit'),
    ({'style': 'fill:red'}, '字段'),
    ({'labels': []}, 'labels'),
    ({'labels': ['甲'] * 101}, 'labels'),
    ({'labels': [['甲'], '乙']}, 'labels'),
    ({'labels': ['甲', '乙' * 41]}, 'labels'),
    ({'series': []}, 'series'),
    ({'series': [{'name': 'a', 'values': [0, 1]}] * 5}, 'series'),
    ({'series': [{'name': 'a', 'values': [0, 1], 'css': 'url(x)'}]}, '字段'),
    ({'series': [{'name': 'a', 'values': [0]}]}, 'values'),
    ({'series': [{'name': 'a', 'values': [0, None]}]}, 'values'),
    ({'series': [{'name': 'a', 'values': [0, True]}]}, 'values'),
    ({'series': [{'name': 'a', 'values': [0, 1], 'low': [0, 1]}]}, 'high'),
    ({'series': [{'name': 'a', 'values': [0, 1], 'low': [1, 1], 'high': [2, 2]}]}, 'low'),
    ({'baseline': 10 ** 100}, 'baseline'),
    ({'baseline': float('nan')}, 'baseline'),
    ({'baseline': float('inf')}, 'baseline'),
    ({'link': 'https://example.org/'}, 'link'),
    ({'link': '#review'}, 'link'),
    ({'link': 'x" onclick="alert(1)'}, 'link'),
])
def test_rejects_invalid_fields(invalid, field):
    with pytest.raises(ValueError, match=field):
        data_charts.parse(json.dumps(chart(**invalid)))


@pytest.mark.parametrize('source', ['[', '[]', '[' * 2000, '{"a":0,"a":1}', '中' * 22000])
def test_rejects_invalid_or_excessive_json(source):
    with pytest.raises(ValueError, match='[一-龥]'):
        data_charts.parse(source)


def figure(**changes):
    html = data_charts.render(json.dumps(chart(**changes)))
    return BeautifulSoup(html, 'html.parser').select_one('figure.lf-chart')


def test_line_band_baseline_and_table_share_the_same_values():
    fig = figure(baseline=90, link='review')
    assert fig.figcaption.text == '召回率'
    assert fig.select_one('a[href="#review"]')
    assert fig.select_one('button[data-lf-legend="0"][aria-pressed="true"]').text == '候选'
    svg = fig.select_one('.lf-chart-scroll > svg.lf-chart-svg')
    assert svg['viewbox'] == f'0 0 {svg["width"]} {svg["height"]}'
    group = svg.select_one('g[data-lf-series="0"]')
    left, right = group.select('circle[data-lf-tip][tabindex="0"]')
    assert left['aria-label'] == left['data-lf-tip']
    assert all(part in left['aria-label'] for part in ('候选', '甲', '91%', '90%', '92%'))
    assert float(left['cx']) < float(right['cx'])
    low_y = float(svg.select_one('line.lf-chart-baseline')['y1'])
    assert float(right['cy']) < float(left['cy']) < low_y
    band = group.select_one('polygon.lf-chart-band')
    points = [tuple(map(float, point.split(','))) for point in band['points'].split()]
    assert len(points) == 4 and (float(left['cx']), low_y) in points
    assert max(y for _, y in points) == low_y
    assert 0 <= min(y for _, y in points) < float(right['cy'])
    table = fig.select_one('details table')
    assert table.select_one('th[scope="col"] + th').text == '候选'
    assert [th.text for th in table.select('th[scope="row"]')] == ['甲', '乙']
    assert all(part in table.td.text for part in ('91%', '90%', '92%'))


def test_chart_text_is_escaped_in_attributes_and_elements():
    payload = '"><svg/onload=alert(1)>&'
    fig = figure(title=payload, labels=[payload], unit='</text>',
                 series=[{'name': payload, 'values': [0]}])
    assert fig.figcaption.text == payload
    assert not fig.select('[onload], script, style, [style], a')
    assert payload in fig.select_one('[data-lf-tip]')['data-lf-tip']
    assert fig.td.text == '0</text>'


@pytest.mark.parametrize('numbers', [[0], [5e-324, 1e-323], [1.0000000000000002, 1.0000000000000004]])
def test_narrow_ranges_have_distinct_ticks_and_finite_positions(numbers):
    svg = figure(labels=['甲', '乙'][:len(numbers)], series=[{'name': 'x', 'values': numbers}]).select_one('.lf-chart-svg')
    ticks = [text.text for text in svg.select('text[text-anchor="end"]')]
    assert len(ticks) >= 3 and len(ticks) == len(set(ticks))
    ys = [float(point['cy']) for point in svg.select('circle')]
    assert all(0 < y < int(svg['height']) for y in ys)
    if len(ys) == 2:
        assert ys[0] > ys[1]


def test_grouped_bars_straddle_zero_and_error_caps_stay_in_range():
    fig = figure(type='bar', baseline=0, series=[
        {'name': '改动', 'values': [6, -3], 'low': [5, -5], 'high': [8, -2]},
        {'name': '对照', 'values': [1, 0]},
    ])
    svg = fig.select_one('.lf-chart-svg')
    first, second = svg.select('g[data-lf-series]')
    assert [g['data-lf-series'] for g in (first, second)] == ['0', '1']
    zero = float(svg.select_one('.lf-chart-baseline')['y1'])
    pos, neg = first.select('rect[data-lf-tip][tabindex="0"]')
    pos2, flat = second.select('rect[data-lf-tip][tabindex="0"]')
    assert float(pos['y']) + float(pos['height']) == pytest.approx(zero, abs=0.01)
    assert float(neg['y']) == zero
    assert float(pos['height']) == pytest.approx(float(neg['height']) * 2, abs=0.02)
    assert float(pos['x']) + float(pos['width']) < float(pos2['x']) < float(neg['x'])
    assert float(flat['height']) > 0 and '0%' in flat['data-lf-tip']
    assert '5%' in pos['data-lf-tip'] and '8%' in pos['data-lf-tip']
    assert len(first.select('path.lf-chart-error[pointer-events="none"]')) == 2
    assert not second.select('path.lf-chart-error')
    assert not svg.select('polygon, polyline')
    assert any(t.text == '8%' for t in svg.select('text'))


@pytest.mark.parametrize('number', [88, -88, 0])
def test_bars_always_include_zero(number):
    svg = figure(type='bar', labels=['A'], series=[{'name': 'a', 'values': [number]}]).select_one('.lf-chart-svg')
    assert any(t.text == '0%' for t in svg.select('text'))
    assert svg.rect and float(svg.rect['height']) > 0


def test_single_observation_shows_the_interval_even_without_a_line():
    svg = figure(labels=['A'], baseline=200, series=[
        {'name': '候选', 'values': [91], 'low': [84], 'high': [94]},
    ]).select_one('.lf-chart-svg')
    assert svg.select_one('path.lf-chart-error')
    assert 0 < float(svg.select_one('.lf-chart-baseline')['y1']) < float(svg.circle['cy'])


def test_rejects_duplicate_fields_and_values_that_would_silently_round_to_zero():
    source = json.dumps(chart())
    with pytest.raises(ValueError, match='重复'):
        data_charts.parse('{"title":"另一个标题",' + source[1:])
    with pytest.raises(ValueError, match='数值'):
        data_charts.parse('{"baseline":1e-500,' + source[1:])


def test_long_labels_fit_svg_budget_and_keep_full_text_in_table_and_tips():
    labels = ['门店' + '长' * 36 + f'{i:02}' for i in range(100)]
    fig = figure(type='bar', labels=labels, unit='每' * 12, baseline=-1e12,
                 series=[{'name': str(i), 'values': [1e12] * len(labels)} for i in range(4)])
    svg = fig.select_one('.lf-chart-svg')
    assert int(svg['width']) <= 32768
    ticks = svg.select('text[text-anchor="middle"]')
    assert len(ticks) == len(labels)
    assert ticks[-1].text.startswith('门店') and ticks[-1].text.endswith('99') and '…' in ticks[-1].text
    assert labels[-1] in svg.select('[data-lf-tip]')[-1]['data-lf-tip']
    assert fig.select('th[scope="row"]')[-1].text == labels[-1]

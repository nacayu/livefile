"""Bounded JSON charts for Livefile. All author text is plain text."""

import json
import math
import re
from decimal import Decimal
from html import escape


_COLORS = ('var(--lf-accent,#1d62ed)', 'var(--lf-success,#2d6f1e)',
           'var(--lf-danger,#bd0e33)', 'var(--lf-warning,#895712)')
_TEXT = 'var(--lf-text,#4c4f69)'
_MUTED = 'var(--lf-text-muted,#696b81)'
_GRID = 'var(--lf-border,#ccd0da)'


def _unique_fields(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError('JSON 字段重复')
    return result


def _float(token):
    value = float(token)
    if value == 0 and re.search('[1-9]', token.lower().split('e')[0]):
        raise ValueError('数值太小')
    return value


def _text(value, field, limit):
    if (not isinstance(value, str) or not value.strip() or len(value) > limit
            or re.search(r'[\x00-\x1f\x7f-\x9f\u2028\u2029\ud800-\udfff\ufffe\uffff]', value)):
        raise ValueError(f'{field} 须为非空单行文本，最多 {limit} 个字符')


def _number(value, field):
    if type(value) not in (int, float) or abs(value) > 1e12 or not math.isfinite(value):
        raise ValueError(f'{field} 须为有限数字，绝对值不能超过 1e12')


def parse(source: str) -> dict:
    """Validate one inline chart and return a reusable JSON object."""
    if len(source) > 65536 or len(source.encode('utf-8', 'surrogatepass')) > 65536:
        raise ValueError('图表 JSON 不能超过 64 KiB')
    try:
        spec = json.loads(source, object_pairs_hook=_unique_fields, parse_float=_float)
    except json.JSONDecodeError as exc:
        raise ValueError(f'JSON 格式错误，检查第 {exc.lineno} 行第 {exc.colno} 列') from exc
    except (ValueError, RecursionError) as exc:
        raise ValueError('请检查 JSON 的重复字段、数值范围和嵌套深度') from exc

    if not isinstance(spec, dict) or spec.keys() - {'type', 'title', 'unit', 'labels', 'series', 'baseline', 'link'}:
        raise ValueError('图表须为 JSON 对象，仅支持 type、title、unit、labels、series、baseline 和 link 字段')
    if spec.get('type') not in ('line', 'bar'):
        raise ValueError('type 须为 line 或 bar')
    _text(spec.get('title'), 'title', 120)
    if 'unit' in spec:
        _text(spec['unit'], 'unit', 12)
    if 'baseline' in spec:
        _number(spec['baseline'], 'baseline')
    if 'link' in spec and (not isinstance(spec['link'], str)
                           or not re.fullmatch('[A-Za-z][A-Za-z0-9_-]{0,63}', spec['link'])):
        raise ValueError('link 须为同文档 ID，以英文字母开头，限字母、数字、下划线和短横线，最多 64 个字符')

    labels = spec.get('labels')
    if not isinstance(labels, list) or not 1 <= len(labels) <= 100:
        raise ValueError('labels 须包含 1 至 100 个标签')
    for label in labels:
        _text(label, 'labels', 40)
    series = spec.get('series')
    if not isinstance(series, list) or not 1 <= len(series) <= 4:
        raise ValueError('series 须包含 1 至 4 个系列')
    for i, item in enumerate(series):
        if not isinstance(item, dict) or item.keys() - {'name', 'values', 'low', 'high'}:
            raise ValueError(f'series[{i}] 须为对象，仅支持 name、values、low 和 high 字段')
        _text(item.get('name'), f'series[{i}].name', 40)
        if ('low' in item) != ('high' in item):
            raise ValueError(f'series[{i}] 须同时提供 low 和 high')
        for field in (('values', 'low', 'high') if 'low' in item else ('values',)):
            values = item.get(field)
            if not isinstance(values, list) or len(values) != len(labels):
                raise ValueError(f'series[{i}].{field} 须为数组，长度须与 labels 一致')
            for j, value in enumerate(values):
                _number(value, f'series[{i}].{field}[{j}]')
        if 'low' in item:
            for j, (lo, value, hi) in enumerate(zip(item['low'], item['values'], item['high'])):
                if not lo <= value <= hi:
                    raise ValueError(f'series[{i}] 第 {j + 1} 个数据点须满足 low ≤ values ≤ high')
    return spec


def _ticks(spec):
    # Decimal keeps adjacent tick labels distinct, even near a float's limits.
    values = [v for item in spec['series'] for field in ('values', 'low', 'high')
              for v in item.get(field, ())]
    if 'baseline' in spec:
        values.append(spec['baseline'])
    if spec['type'] == 'bar':
        values.append(0)
    low, high = Decimal(str(min(values))), Decimal(str(max(values)))
    if low == high:
        padding = abs(low) / 10 or Decimal(1)
        low, high = low - padding, high + padding
    target = (high - low) / 5
    scale = Decimal(10) ** target.adjusted()
    step = min((scale * k for k in (1, 2, 5, 10)), key=lambda v: abs(v - target))
    return [i * step for i in range(math.floor(low / step), math.ceil(high / step) + 1)]


def _format(number):
    value = Decimal(str(number)).normalize()
    if not value:
        return '0'
    return format(value, 'f' if -4 <= value.adjusted() <= 8 else 'e')


def _datum(item, j, unit):
    text = _format(item['values'][j]) + unit
    if 'low' in item:
        text += f"（{_format(item['low'][j])}{unit} 至 {_format(item['high'][j])}{unit}）"
    return text


def _width(text):
    return sum(9 if c.isascii() and c not in 'MWmw@%' else 14 for c in text)


def _error_bar(x, top, bottom, cap):
    path = (f'M{x:.2f} {top:.2f}V{bottom:.2f}'
            f'M{x-cap:.2f} {top:.2f}H{x+cap:.2f}M{x-cap:.2f} {bottom:.2f}H{x+cap:.2f}')
    return (f'<path class="lf-chart-error" d="{path}" stroke="{_TEXT}" stroke-width="1.8" '
            'stroke-linecap="round" fill="none" pointer-events="none"/>')


def _plot(spec):
    labels, series, unit = spec['labels'], spec['series'], spec.get('unit', '')
    bars = spec['type'] == 'bar'
    ticks = _ticks(spec)
    tick_text = [_format(value) + unit for value in ticks]
    left = max(map(_width, tick_text)) + 22
    label_width = max(map(_width, labels))
    pitch = max(48, label_width + 16, len(series) * 28 if bars else 0)
    pitch = min(pitch, (32768 - left - 16) // len(labels))
    width = max(760, left + pitch * len(labels) + 16)
    compact_pitch = max(32, label_width + 2, len(series) * 24 if bars else 0)
    compact = min(width, max(280, left + compact_pitch * len(labels) + 16))
    right = width - 16
    if bars or len(labels) == 1:
        dx = (right - left) / len(labels)
        xs = [left + (j + .5) * dx for j in range(len(labels))]
        bar_step = min(56, .76 * dx / len(series))
    else:
        dx = (right - left - pitch) / (len(labels) - 1)
        xs = [left + pitch / 2 + j * dx for j in range(len(labels))]

    def y(value):
        return float(272 - 256 * (Decimal(str(value)) - ticks[0]) / (ticks[-1] - ticks[0]))

    svg = [
        f'<svg class="lf-chart-svg" width="{width}" height="316" viewBox="0 0 {width} 316" '
        f'data-lf-min-width="{compact}" data-lf-left="{left}" '
        f'role="group" aria-label="{escape(spec["title"])}" font-size="13" fill="{_MUTED}">'
    ]
    for value, label in zip(ticks, tick_text):
        cy = y(value)
        if 'baseline' not in spec or abs(cy - y(spec['baseline'])) > 1:
            svg.append(f'<line x1="{left}" x2="{right}" y1="{cy:.2f}" y2="{cy:.2f}" '
                       f'stroke="{_GRID if value else _MUTED}"/>')
        svg.append(f'<text x="{left - 10}" y="{cy + 4.5:.2f}" text-anchor="end">{escape(label)}</text>')
    for x, label in zip(xs, labels):
        if _width(label) > pitch - 16:
            # Keep both ends of an identifier. Tips and the table use the full label.
            side = ((pitch - 16) // 14 - 1) // 2
            label = label[:side] + '…' + label[-side:]
        svg.append(f'<text x="{x:.2f}" y="300" text-anchor="middle">{escape(label)}</text>')

    def points(values):
        return [f'{x:.2f},{y(value):.2f}' for x, value in zip(xs, values)]

    for i, item in enumerate(series):
        color = _COLORS[i]
        svg.append(f'<g data-lf-series="{i}" fill="{color}">')
        if not bars and len(labels) > 1:
            if 'low' in item:
                band = points(item['high']) + points(item['low'])[::-1]
                svg.append(f'<polygon class="lf-chart-band" points="{" ".join(band)}" '
                           'fill-opacity=".14" pointer-events="none"/>')
            line = ' '.join(points(item['values']))
            svg.append(f'<polyline points="{line}" fill="none" stroke="{color}" stroke-width="2.5" '
                       'stroke-linejoin="round" pointer-events="none"/>')
        for j, (x, value) in enumerate(zip(xs, item['values'])):
            tip = escape(f"{labels[j]} · {item['name']}  {_datum(item, j, unit)}")
            attrs = f'tabindex="0" role="img" data-lf-tip="{tip}" aria-label="{tip}"'
            if bars:
                x += (i - (len(series) - 1) / 2) * bar_step
                w = bar_step - 4
                zero, cy = y(0), y(value)
                svg.append(f'<rect x="{x - w / 2:.2f}" y="{min(cy, zero):.2f}" width="{w:.2f}" '
                           f'height="{max(1, abs(cy - zero)):.2f}" rx="2" fill-opacity=".72" {attrs}/>')
            else:
                svg.append(f'<circle cx="{x:.2f}" cy="{y(value):.2f}" r="5" stroke="var(--lf-surface,#eff1f5)" '
                           f'stroke-width="2" {attrs}/>')
            if 'low' in item and (bars or len(labels) == 1):
                svg.append(_error_bar(x, y(item['high'][j]), y(item['low'][j]), min(7, w / 3) if bars else 6))
        svg.append('</g>')
    if 'baseline' in spec:
        cy = y(spec['baseline'])
        svg.append(f'<line class="lf-chart-baseline" x1="{left}" x2="{right}" y1="{cy:.2f}" y2="{cy:.2f}" '
                   f'stroke="{_TEXT}" stroke-width="1.5" stroke-dasharray="7 5" pointer-events="none"/>')
    return ''.join(svg) + '</svg>'


def render(source: str) -> str:
    """Render a chart, keeping all values available without reader scripts."""
    spec = parse(source)
    title, series, unit = escape(spec['title']), spec['series'], spec.get('unit', '')
    parts = [f'<figure class="lf-chart"><figcaption>{title}</figcaption><div class="lf-chart-legend">']
    for i, item in enumerate(series):
        parts.append(f'<button type="button" data-lf-legend="{i}" aria-pressed="true">'
                     f'<svg width="12" height="12" aria-hidden="true"><circle cx="6" cy="6" r="5" '
                     f'fill="{_COLORS[i]}"/></svg>{escape(item["name"])}</button>')
    if 'baseline' in spec:
        parts.append('<span class="lf-chart-baseline-label"><svg width="18" height="12" aria-hidden="true">'
                     f'<path d="M0 6H18" stroke="{_TEXT}" stroke-width="1.5" stroke-dasharray="5 3"/></svg>'
                     f'基线 {_format(spec["baseline"])}{escape(unit)}</span>')
    parts.append(f'</div><div class="lf-chart-scroll">{_plot(spec)}</div>'
                 f'<details class="lf-chart-data"><summary>查看数据表</summary><table aria-label="{title}">'
                 '<thead><tr><th scope="col">标签</th>')
    parts.extend(f'<th scope="col">{escape(item["name"])}</th>' for item in series)
    parts.append('</tr></thead><tbody>')
    for j, label in enumerate(spec['labels']):
        parts.append(f'<tr><th scope="row">{escape(label)}</th>')
        parts.extend(f'<td>{escape(_datum(item, j, unit))}</td>' for item in series)
        parts.append('</tr>')
    parts.append('</tbody></table></details>')
    if 'link' in spec:
        parts.append(f'<a class="lf-chart-link" href="#{spec["link"]}">查看详情</a>')
    return ''.join(parts) + '</figure>'

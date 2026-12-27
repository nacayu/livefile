#!/usr/bin/env python3
"""Generate a small set of semantic diagrams without hand-written SVG geometry.

Agent owns content; this tool owns layout, escaping, local IDs and figure
semantics. It writes ordinary self-contained HTML/SVG, not a Livefile copy.
Use only when the user has authorized a source-file write. Never publish here.
"""
import argparse
import html
import json
import re
import sys
import unicodedata
from pathlib import Path
from xml.etree import ElementTree

import yaml

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / 'assets' / 'diagrams' / 'catalog.yml'
ID = re.compile(r'^[a-z][a-z0-9-]{1,31}$')
KINDS = {'normal', 'input', 'gate', 'success', 'warning', 'store'}


class DiagramInputError(ValueError):
    pass


def text(value, field, maximum=80, optional=False):
    if optional and value == '':
        return ''
    if not isinstance(value, str) or not value.strip():
        raise DiagramInputError(f'{field} must be a non-empty string')
    value = ' '.join(value.split())
    if len(value) > maximum:
        raise DiagramInputError(f'{field} exceeds {maximum} characters')
    if any(ord(char) < 32 for char in value):
        raise DiagramInputError(f'{field} contains control characters')
    return value


def visual_width(value):
    return sum(2 if unicodedata.east_asian_width(c) in ('W', 'F') else 1 for c in value)


def wrap(value, maximum=24, max_lines=3):
    value = text(value, 'label')
    lines, current, width = [], '', 0
    for char in value:
        w = 2 if unicodedata.east_asian_width(char) in ('W', 'F') else 1
        if current and width + w > maximum:
            lines.append(current)
            current, width = '', 0
        current += char
        width += w
    if current:
        lines.append(current)
    if len(lines) > max_lines:
        raise DiagramInputError(f'label needs more than {max_lines} lines: {value}')
    return lines


def require_list(data, key, minimum, maximum):
    value = data.get(key)
    if not isinstance(value, list) or not minimum <= len(value) <= maximum:
        raise DiagramInputError(f'{key} must contain {minimum}..{maximum} items')
    return value


def node(raw, index):
    if not isinstance(raw, dict):
        raise DiagramInputError('each node must be a mapping')
    ident = raw.get('id')
    if not isinstance(ident, str) or not ID.fullmatch(ident):
        raise DiagramInputError('node id must be lowercase letters/digits/hyphens, max 32 chars')
    kind = raw.get('kind', 'normal')
    if kind not in KINDS:
        raise DiagramInputError(f'unsupported kind {kind}; choose {sorted(KINDS)}')
    return {'id': ident, 'label': text(raw.get('label'), f'nodes[{index}].label'),
            'detail': text(raw.get('detail', ''), f'nodes[{index}].detail', 100, optional=True),
            'kind': kind}


def unique_nodes(raw_nodes, minimum, maximum):
    nodes = [node(raw, i) for i, raw in enumerate(require_list(raw_nodes, 'nodes', minimum, maximum))]
    ids = [n['id'] for n in nodes]
    if len(set(ids)) != len(ids):
        raise DiagramInputError('node ids must be unique')
    return {n['id']: n for n in nodes}


def edges(raw_edges, nodes, maximum=24):
    raw_edges = require_list({'edges': raw_edges}, 'edges', 1, maximum)
    result = []
    for i, raw in enumerate(raw_edges):
        if not isinstance(raw, dict):
            raise DiagramInputError(f'edges[{i}] must be a mapping')
        source, target = raw.get('from'), raw.get('to')
        if source not in nodes or target not in nodes:
            raise DiagramInputError(f'edges[{i}] refers to an unknown node')
        style = raw.get('style', 'solid')
        if style not in ('solid', 'dashed', 'dotted'):
            raise DiagramInputError('edge style must be solid, dashed or dotted')
        result.append((source, target, style, raw.get('label', '')))
    return result


def common(data):
    title = text(data.get('title'), 'title', 60)
    description = text(data.get('description', title), 'description', 240)
    caption = text(data.get('caption', '按节点顺序阅读；虚线表示反馈或异步关系。'), 'caption', 200)
    limitation = text(data.get('limitation', '这是结构示意，具体实现与数值以正文证据为准。'), 'limitation', 200)
    evidence = data.get('evidence', 'design')
    if evidence not in ('design', 'measured', 'illustrative'):
        raise DiagramInputError('evidence must be design, measured or illustrative')
    return title, description, caption, limitation, evidence


def esc(value):
    return html.escape(str(value), quote=True)


def label_lines(value, x, y, css='b', maximum=24, max_lines=3, anchor='middle'):
    lines = wrap(value, maximum, max_lines)
    spans = ''.join(f'<tspan x="{x}" dy="{0 if i == 0 else 20}">{esc(line)}</tspan>'
                    for i, line in enumerate(lines))
    return f'<text x="{x}" y="{y}" text-anchor="{anchor}" class="{css}">{spans}</text>'


def arrow_marker(prefix, warm=False):
    suffix = 'warm' if warm else 'arrow'
    return (f'<marker id="{prefix}-{suffix}" viewBox="0 0 10 10" refX="9" refY="5" '
            f'markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L10 5L0 10Z" '
            f'class="{"arrow-warm" if warm else "arrow"}"/></marker>')


def edge_path(source, target, prefix, style='solid', label=''):
    sx, sy, sw, sh = source
    tx, ty, tw, th = target
    if abs((sy + sh / 2) - (ty + th / 2)) < 1:
        x1, y1 = sx + sw, sy + sh / 2
        x2, y2 = tx, ty + th / 2
        middle = (x1 + x2) / 2
        path = f'M{x1:g} {y1:g}C{middle:g} {y1:g} {middle:g} {y2:g} {x2:g} {y2:g}'
    else:
        # Cross-plane links route through the right gutter. A direct cubic
        # would pass through unrelated planes and misrepresent ownership.
        x1, y1 = sx + sw / 2, sy + sh
        x2, y2 = tx + tw / 2, ty
        middle = 600
        path = f'M{x1:g} {y1:g}V{y1 + 14:g}H{middle:g}V{y2 - 14:g}H{x2:g}V{y2:g}'
    classes = 'edge' + (' ' + style if style != 'solid' else '')
    out = f'<path d="{path}" class="{classes}" marker-end="url(#{prefix}-arrow)"/>'
    if label:
        out += label_lines(text(label, 'edge label', 40), middle, (y1 + y2) / 2 - 9,
                           css='s muted', maximum=20, max_lines=1)
    return out


def node_box(item, geometry, prefix):
    x, y, w, h = geometry
    out = [f'<g id="{prefix}-{item["id"]}">',
           f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" class="node {item["kind"]}"/>']
    out.append(label_lines(item['label'], x + w / 2, y + 30, css='h', maximum=max(12, int(w / 7.2))))
    if item['detail']:
        out.append(label_lines(item['detail'], x + w / 2, y + h - 25,
                               css='s muted', maximum=max(16, int(w / 5.8)), max_lines=2))
    out.append('</g>')
    return ''.join(out)


def architecture(data):
    title, description, caption, limitation, evidence = common(data)
    planes = require_list(data, 'planes', 2, 4)
    nodes = {}
    for i, plane in enumerate(planes):
        if not isinstance(plane, dict):
            raise DiagramInputError('each plane must be a mapping')
        plane['nodes'] = require_list(plane, 'nodes', 1, 4)
        for j, raw in enumerate(plane['nodes']):
            item = node(raw, j)
            if item['id'] in nodes:
                raise DiagramInputError('node ids must be globally unique')
            nodes[item['id']] = item
    if len(nodes) > 12:
        raise DiagramInputError('architecture supports at most 12 nodes')
    plane_edges = edges(data.get('edges'), nodes)
    prefix = 'lf-architecture'
    parts = [f'<svg class="lf-generated-svg" viewBox="0 0 1200 690" role="img" '
             f'aria-labelledby="{prefix}-title {prefix}-desc" xmlns="http://www.w3.org/2000/svg">',
             f'<title id="{prefix}-title">{esc(title)}</title><desc id="{prefix}-desc">{esc(description)}</desc>',
             f'<defs>{arrow_marker(prefix)}</defs>',
             f'<text x="28" y="42" class="st">{esc(title)}</text>',
             '<text x="28" y="66" class="s muted">按平面读职责，沿箭头读关系；每条边都要在正文中有解释。</text>']
    geometry = {}
    for i, plane in enumerate(planes):
        y = 90 + i * 140
        name = text(plane.get('name'), f'planes[{i}].name', 40)
        parts.append(f'<rect x="28" y="{y}" width="1144" height="120" rx="9" class="plane"/>')
        parts.append(label_lines(name, 48, y + 32, css='h accent', maximum=16, max_lines=2, anchor='start'))
        plane_nodes = plane['nodes']
        gap = 18
        w = min(210, (890 - gap * (len(plane_nodes) - 1)) // len(plane_nodes))
        for j, raw in enumerate(plane_nodes):
            item = nodes[raw['id']]
            geom = (202 + j * (w + gap), y + 18, w, 84)
            geometry[item['id']] = geom
            parts.append(node_box(item, geom, prefix))
    for source, target, style, label in plane_edges:
        parts.append(edge_path(geometry[source], geometry[target], prefix, style, label))
    parts.append(f'<text x="28" y="665" class="s muted">{esc(description)}</text></svg>')
    return figure(title, ''.join(parts), caption, limitation, evidence)


def learning_loop(data):
    title, description, caption, limitation, evidence = common(data)
    stages = require_list(data, 'stages', 4, 5)
    if not isinstance(data.get('feedback'), dict):
        raise DiagramInputError('feedback must identify from, to and label')
    normalized = {'nodes': stages}
    nodes = unique_nodes(normalized, 4, 5)
    feedback = data['feedback']
    if feedback.get('from') not in nodes or feedback.get('to') not in nodes:
        raise DiagramInputError('feedback refers to an unknown stage')
    feedback_label = text(feedback.get('label'), 'feedback.label', 60)
    prefix = 'lf-learning-loop'
    n = len(stages)
    w = 196 if n == 5 else 230
    gap = (1100 - n * w) / (n - 1)
    geometry = {stage['id']: (50 + i * (w + gap), 210, w, 120)
                for i, stage in enumerate(stages)}
    parts = [f'<svg class="lf-generated-svg" viewBox="0 0 1200 640" role="img" '
             f'aria-labelledby="{prefix}-title {prefix}-desc" xmlns="http://www.w3.org/2000/svg">',
             f'<title id="{prefix}-title">{esc(title)}</title><desc id="{prefix}-desc">{esc(description)}</desc>',
             f'<defs>{arrow_marker(prefix)}{arrow_marker(prefix, warm=True)}</defs>',
             f'<text x="28" y="42" class="st">{esc(title)}</text>',
             '<text x="28" y="66" class="s muted">主循环从左到右；底部回边表达下一轮输入或版本反馈。</text>']
    for i in range(n - 1):
        parts.append(edge_path(geometry[stages[i]['id']], geometry[stages[i + 1]['id']], prefix))
    for stage in stages:
        parts.append(node_box(nodes[stage['id']], geometry[stage['id']], prefix))
    sx, sy, sw, sh = geometry[feedback['from']]
    tx, ty, tw, th = geometry[feedback['to']]
    start, end = sx + sw / 2, tx + tw / 2
    parts.append(f'<path d="M{start:g} {sy + sh:g}C{start:g} 520 {end:g} 520 {end:g} {ty + th:g}" '
                 f'class="edge dashed warm" marker-end="url(#{prefix}-warm)"/>')
    parts.append(label_lines(feedback_label, 600, 495, css='b warning-text', maximum=40, max_lines=2))
    parts.append(f'<rect x="80" y="555" width="1040" height="50" rx="7" class="note"/>')
    parts.append(label_lines(description, 600, 585, css='b', maximum=100, max_lines=1))
    parts.append('</svg>')
    return figure(title, ''.join(parts), caption, limitation, evidence)


def tensor_lineage(data):
    title, description, caption, limitation, evidence = common(data)
    stages = require_list(data, 'stages', 3, 5)
    dimensions = require_list(data, 'dimensions', 2, 4)
    normalized_nodes = []
    for i, stage in enumerate(stages):
        if not isinstance(stage, dict):
            raise DiagramInputError('each stage must be a mapping')
        normalized_nodes.append({'id': stage.get('id'), 'label': stage.get('label'),
                                 'detail': stage.get('operation', ''), 'kind': stage.get('kind', 'normal')})
    nodes = unique_nodes({'nodes': normalized_nodes}, 3, 5)
    prefix = 'lf-tensor-lineage'
    w, gap = 200, 25
    geometry = {stage['id']: (40 + i * (w + gap), 190, w, 170)
                for i, stage in enumerate(stages)}
    parts = [f'<svg class="lf-generated-svg" viewBox="0 0 1200 650" role="img" '
             f'aria-labelledby="{prefix}-title {prefix}-desc" xmlns="http://www.w3.org/2000/svg">',
             f'<title id="{prefix}-title">{esc(title)}</title><desc id="{prefix}-desc">{esc(description)}</desc>',
             f'<defs>{arrow_marker(prefix)}</defs>',
             f'<text x="28" y="42" class="st">{esc(title)}</text>',
             '<text x="28" y="66" class="s muted">每一行保留维度含义；改形状时必须同步说明 mask、label 与索引。</text>']
    for i in range(len(stages) - 1):
        parts.append(edge_path(geometry[stages[i]['id']], geometry[stages[i + 1]['id']], prefix))
    for i, stage in enumerate(stages):
        x, y, w, h = geometry[stage['id']]
        parts.append(node_box(nodes[stage['id']], (x, y, w, 72), prefix))
        for j, dimension in enumerate(dimensions):
            if not isinstance(dimension, str):
                raise DiagramInputError('dimensions must be strings')
            key = f'dimensions[{j}]'
            value = text(stage.get(key), f'stages[{i}].{key}', 40)
            dy = 292 + j * 65
            parts.append(f'<rect x="{x}" y="{dy}" width="{w}" height="49" rx="5" class="tensor"/>')
            parts.append(label_lines(dimension, x + 12, dy + 22, css='s accent', maximum=10, max_lines=1, anchor='start'))
            parts.append(label_lines(value, x + w / 2 + 20, dy + 21, css='mono b', maximum=18, max_lines=1))
    parts.append(f'<rect x="40" y="565" width="1100" height="50" rx="7" class="note"/>')
    parts.append(label_lines(description, 590, 596, css='b', maximum=100, max_lines=1))
    parts.append('</svg>')
    return figure(title, ''.join(parts), caption, limitation, evidence)


GENERATORS = {'architecture': architecture, 'learning-loop': learning_loop, 'tensor-lineage': tensor_lineage}
STYLE = '''
.lf-diagram-figure{margin:1.5em 0;border:1px solid var(--lf-border,#c8d5ca);background:var(--lf-surface,#fffdf8)}
.lf-diagram-scroll{overflow-x:auto;overscroll-behavior-x:contain;padding:8px}
.lf-generated-svg{display:block;width:100%;min-width:1200px;height:auto}
.lf-generated-svg text{font-family:var(--lf-font-sans,system-ui,sans-serif);fill:var(--lf-text,#193e34)}
.lf-generated-svg .st{font-size:22px;font-weight:700}.lf-generated-svg .h{font-size:16px;font-weight:700}
.lf-generated-svg .b{font-size:13px}.lf-generated-svg .s{font-size:11px}.lf-generated-svg .muted{fill:var(--lf-text-muted,#6b7a70)}
.lf-generated-svg .accent,.lf-generated-svg .arrow{fill:var(--lf-accent,#276b54)}
.lf-generated-svg .warning-text,.lf-generated-svg .arrow-warm{fill:var(--lf-warning,#b5633e)}
.lf-generated-svg .mono{font-family:var(--lf-font-mono,monospace)}
.lf-generated-svg .plane{fill:var(--lf-surface-subtle,#e4eee5);stroke:var(--lf-border,#c8d5ca)}
.lf-generated-svg .node,.lf-generated-svg .tensor{fill:var(--lf-surface-raised,#fffdf8);stroke:var(--lf-accent,#276b54);stroke-width:1.4}
.lf-generated-svg .input{fill:var(--lf-info-soft,#e6f0ed)}.lf-generated-svg .gate{fill:var(--lf-warning-soft,#f5e6d9);stroke:var(--lf-warning,#b5633e)}
.lf-generated-svg .success{fill:var(--lf-success-soft,#e4eee5)}.lf-generated-svg .warning{fill:var(--lf-danger-soft,#f5e6d9);stroke:var(--lf-warning,#b5633e)}
.lf-generated-svg .store{fill:var(--lf-info-soft,#e6f0ed);stroke-dasharray:3 2}
.lf-generated-svg .edge{fill:none;stroke:var(--lf-accent,#276b54);stroke-width:1.7}.lf-generated-svg .dashed{stroke-dasharray:6 5}.lf-generated-svg .dotted{stroke-dasharray:2 5}.lf-generated-svg .warm{stroke:var(--lf-warning,#b5633e)}
.lf-generated-svg .note{fill:var(--lf-surface-subtle,#e4eee5)}
.lf-diagram-figure figcaption{padding:12px 16px;border-top:1px solid var(--lf-border,#c8d5ca);font-size:12px;text-align:left}
.lf-diagram-figure figcaption p{margin:3px 0}.lf-diagram-limit{color:var(--lf-text-muted,#6b7a70)}
.lf-diagram-evidence{font-weight:600}
'''
EVIDENCE_LABELS = {'design': '设计示意：不证明实现或效果', 'measured': '实测内容：来源与口径见正文', 'illustrative': '虚构示例：不代表真实结果'}


def figure(title, svg, caption, limitation, evidence):
    return (f'<figure class="lf-diagram-figure"><div class="lf-diagram-scroll" role="region" tabindex="0" '
            f'aria-label="{esc(title)}，可横向滚动">{svg}</div><figcaption>'
            f'<p class="lf-diagram-evidence">{esc(EVIDENCE_LABELS[evidence])}</p>'
            f'<p><strong>读法</strong> {esc(caption)}</p>'
            f'<p class="lf-diagram-limit"><strong>局限</strong> {esc(limitation)}</p>'
            f'</figcaption></figure>\n<style>{STYLE}</style>\n')


def generate(data, marker=None):
    if not isinstance(data, dict):
        raise DiagramInputError('input must be a mapping')
    template = data.get('template')
    if template not in GENERATORS:
        raise DiagramInputError(f'template must be one of {sorted(GENERATORS)}')
    if marker is None:
        marker = 'lf-' + template
    if not ID.fullmatch(marker):
        raise DiagramInputError('marker must be a lowercase HTML id, max 32 chars')
    # Each instance owns its marker/title/desc/arrow IDs, so multiple generated
    # figures can coexist in one HTML document without cross-referencing.
    global_prefix = re.compile(r'\blf-(?:architecture|learning-loop|tensor-lineage)-')
    fragment = global_prefix.sub(marker + '-', GENERATORS[template](data))
    return f'<div id="{marker}" data-lf-template="{esc(template)}">\n{fragment}</div>\n'


def replace_figure(document, fragment, marker):
    """Replace one explicit generated-figure container in an HTML source string."""
    if not ID.fullmatch(marker):
        raise DiagramInputError('marker must be a lowercase HTML id, max 32 chars')
    match = re.search(rf'<div\s+id="{re.escape(marker)}"\s+data-lf-template="[^"]+">', document)
    if not match:
        raise DiagramInputError(f'generated figure container not found: {marker}')
    close = document.find('\n</div>\n', match.end())
    if close < 0:
        raise DiagramInputError(f'generated figure container is incomplete: {marker}')
    return document[:match.start()] + fragment.rstrip() + document[close + len('\n</div>\n'):]


def load(path):
    if path == '-':
        raw = sys.stdin.read()
    else:
        raw = Path(path).read_text(encoding='utf-8')
    try:
        return yaml.safe_load(raw)
    except yaml.YAMLError as exc:
        raise DiagramInputError(f'invalid YAML: {exc}') from exc


def catalog():
    data = yaml.safe_load(CATALOG.read_text(encoding='utf-8'))
    if not isinstance(data, dict) or data.get('version') != 1:
        raise DiagramInputError('catalog version must be 1')
    seen = set()
    for item in data.get('templates', []):
        if item['id'] in seen:
            raise DiagramInputError('duplicate catalog id')
        seen.add(item['id'])
        if not (CATALOG.parent / item['source']).is_file():
            raise DiagramInputError(f'missing template source: {item["source"]}')
        if item.get('generator') and item['generator'] not in GENERATORS:
            raise DiagramInputError('catalog references an unknown generator')
    return data['templates']


def check_fragment(fragment):
    if '<script' in fragment.lower() or re.search(r'\bon\w+\s*=', fragment):
        raise DiagramInputError('active content is forbidden')
    svg_start = fragment.index('<svg')
    svg_end = fragment.rindex('</svg>') + len('</svg>')
    root = ElementTree.fromstring(fragment[svg_start:svg_end])
    if root.get('viewBox') is None or root.get('role') != 'img':
        raise DiagramInputError('SVG needs viewBox and role=img')
    ids = [el.get('id') for el in root.iter() if el.get('id')]
    if len(ids) != len(set(ids)):
        raise DiagramInputError('SVG ids must be unique')
    for element in root.iter():
        if element.tag.rsplit('}', 1)[-1] == 'text':
            content = ''.join(element.itertext()).strip()
            if content:
                x, y = float(element.get('x', 0)), float(element.get('y', 0))
                if x < 0 or x > 1200 or y < 0:
                    raise DiagramInputError('text origin escapes the SVG canvas')
    return {'valid': True, 'ids': len(ids), 'bytes': len(fragment.encode('utf-8'))}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    sub.add_parser('list', help='list available templates as JSON')
    render = sub.add_parser('render', help='render one YAML/JSON description to a complete HTML fragment')
    render.add_argument('input', help='YAML/JSON path or - for stdin')
    render.add_argument('--output', required=True, help='new or explicitly replaced HTML fragment path')
    render.add_argument('--marker', help='unique instance ID, default derived from the template')
    render.add_argument('--into', help='existing HTML source containing the generated container to replace')
    check = sub.add_parser('check', help='check a generated fragment')
    check.add_argument('input')
    args = parser.parse_args(argv)
    try:
        if args.action == 'list':
            result = catalog()
        elif args.action == 'render':
            output = Path(args.output)
            if not output.is_absolute():
                raise DiagramInputError('--output must be an explicit absolute path')
            fragment = generate(load(args.input), marker=args.marker)
            if args.into:
                destination = Path(args.into)
                if not destination.is_absolute():
                    raise DiagramInputError('--into must be an explicit absolute HTML path')
                fragment = replace_figure(destination.read_text(encoding='utf-8'), fragment,
                                          args.marker or 'lf-' + load(args.input)['template'])
            result = check_fragment(fragment)
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(fragment, encoding='utf-8')
            result['output'] = str(output)
        else:
            result = check_fragment(Path(args.input).read_text(encoding='utf-8'))
    except (DiagramInputError, OSError, ElementTree.ParseError) as exc:
        print(json.dumps({'ok': False, 'error': str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps({'ok': True, 'result': result}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.dont_write_bytecode = True
    sys.exit(main())

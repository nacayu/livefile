"""A dark-theme reader must keep Mermaid diagrams readable.

Mermaid bakes its colours into the SVG's own scoped <style> block, so the
`.mermaid-diagram` custom properties in reader.css never reach the diagram. On a
dark page the nodes keep a white stroke and near-black text, which is close to
unreadable. reader.css therefore has to override the SVG's own rules per theme.
"""
import sys
from pathlib import Path

import pytest
import tinycss2

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import rich_markdown  # noqa: E402
import server  # noqa: E402

MERMAID = '```mermaid\nflowchart LR\n  A["输入"] --> B["校验"]\n```\n'


def _reader_css():
    return (Path(__file__).resolve().parents[1] / 'static' / 'reader.css').read_text(encoding='utf-8')


def _rules(css):
    return [r for r in tinycss2.parse_stylesheet(css, skip_whitespace=True, skip_comments=True)
            if r.type == 'qualified-rule']


def _decls(rule):
    """Return {name: (value, important)}; tinycss2 keeps !important as a flag."""
    out = {}
    for d in tinycss2.parse_declaration_list(rule.content, skip_whitespace=True,
                                             skip_comments=True):
        if d.type != 'declaration':
            continue
        out[d.name] = (tinycss2.serialize(d.value).strip(), bool(d.important))
    return out


def _dark_rules(css):
    out = {}
    for r in _rules(css):
        selector = tinycss2.serialize(r.prelude).strip()
        if 'data-theme="dark"' in selector and 'mermaid-diagram' in selector:
            out[selector] = _decls(r)
    return out


def test_rendered_diagram_colours_are_baked_into_the_svg_not_css_variables():
    """The premise: the SVG carries its own colours, so reader variables miss it."""
    html = server.html_for(MERMAID.encode(), '.md', render_diagrams=True)
    assert '<svg' in html
    # The diagram's own style block decides node fill and text colour.
    assert 'fill:#1f2328' in html or 'fill: #1f2328' in html
    # Nothing inside the SVG reads the reader's custom properties.
    svg = html[html.index('<svg'):html.index('</svg>')]
    assert 'var(--lf-' not in svg, \
        'the SVG must not rely on reader variables; that is why overrides are needed'


def test_dark_theme_overrides_node_text_and_edges_with_reader_tokens():
    css = _reader_css()
    dark = _dark_rules(css)
    assert dark, 'reader.css must carry dark-theme rules for .mermaid-diagram'

    joined = ' '.join(v for d in dark.values() for v, _ in d.values())
    for token in ('--lf-text', '--lf-surface'):
        assert token in joined, f'dark diagram overrides must read {token}'

    selectors = ' '.join(dark)
    # The three parts that go unreadable on a dark page must all be covered.
    for needed in ('.node', 'text', '.edgePath'):
        assert needed in selectors, f'dark overrides must cover {needed}'


def test_every_dark_diagram_override_is_important():
    """The SVG's own scoped rules win on specificity, so overrides need !important."""
    css = _reader_css()
    for selector, decls in _dark_rules(css).items():
        for name, (_, important) in decls.items():
            assert important, \
                f'{selector} {{ {name} }} must be !important to beat the SVG style block'


def test_light_theme_diagram_rules_are_not_overridden():
    """Only the dark palette is overridden; a light page keeps Mermaid's own look."""
    css = _reader_css()
    for selector in _dark_rules(css):
        assert 'data-theme="light"' not in selector
    assert not [s for s in _dark_rules(css) if 'data-theme="light"' in s]


def test_markdown_render_still_carries_no_script():
    """The dark fix is CSS only; the reader strips scripts."""
    html = rich_markdown.render(MERMAID, render_diagrams=True)
    assert '<script' not in html

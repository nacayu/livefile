"""Table affordances for status labels, numeric columns and captions.

Covers the three additions to reader.css: semantic badges written as a plain
`<span class>` inside a Markdown table, right-aligned numeric cells, and a
caption above the table. The reader strips scripts, so these must be pure CSS.
"""
import sys
from pathlib import Path

import pytest
import tinycss2

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import rich_markdown  # noqa: E402

BADGE_MD = (
    '| 方案 | 成本 | 结论 |\n'
    '|---|---|---|\n'
    '| 主题配置 | <span class="num">0.5 天</span> '
    '| <span class="lf-badge lf-badge-success">✓ 值得做</span> |\n'
)


def _reader_css():
    path = Path(__file__).resolve().parents[1] / 'static' / 'reader.css'
    return path.read_text(encoding='utf-8')


def _rules(css):
    return [r for r in tinycss2.parse_stylesheet(css, skip_whitespace=True, skip_comments=True)
            if r.type == 'qualified-rule']


def _decls(rule):
    return {d.name: tinycss2.serialize(d.value).strip()
            for d in tinycss2.parse_declaration_list(rule.content, skip_whitespace=True,
                                                     skip_comments=True)
            if d.type == 'declaration'}


def _rule(css, selector):
    for r in _rules(css):
        if tinycss2.serialize(r.prelude).strip() == selector:
            return r
    return None


def test_markdown_table_keeps_the_badge_span_and_its_class():
    """A plain span written in a Markdown table cell must survive rendering."""
    html = rich_markdown.render(BADGE_MD)
    assert '<span class="lf-badge lf-badge-success">' in html
    assert '<span class="num">' in html
    assert '✓ 值得做' in html


def test_badge_classes_are_styled_with_reader_tokens_not_hardcoded_hex():
    """Badges must follow the reader theme, so they use the --lf-* tokens."""
    css = _reader_css()
    for selector, token in (
        ('.lf-badge-success', '--lf-success'),
        ('.lf-badge-warning', '--lf-warning'),
        ('.lf-badge-danger', '--lf-danger'),
        ('.lf-badge-info', '--lf-info'),
    ):
        rule = _rule(css, selector)
        assert rule is not None, f'reader.css must style {selector}'
        decls = _decls(rule)
        assert token in decls.get('color', ''), f'{selector} must colour text with {token}'
        assert 'var(' in decls.get('background', ''), \
            f'{selector} must take its background from a token'


def test_badge_base_rule_is_a_pill_that_never_wraps():
    css = _reader_css()
    rule = _rule(css, '.lf-badge')
    assert rule is not None, 'reader.css must define the shared .lf-badge rule'
    decls = _decls(rule)
    assert decls.get('display') == 'inline-block'
    assert 'border-radius' in decls
    assert decls.get('white-space') == 'nowrap', \
        'a status label must not break across lines inside a narrow cell'


def test_numeric_cells_are_right_aligned_with_tabular_figures():
    """Right alignment alone leaves decimals ragged; tabular-nums fixes that."""
    css = _reader_css()
    rule = _rule(css, 'td.num, th.num')
    assert rule is not None, 'reader.css must define the numeric column rule'
    decls = _decls(rule)
    assert decls.get('text-align') == 'right'
    assert decls.get('font-variant-numeric') == 'tabular-nums'
    assert decls.get('white-space') == 'nowrap'


def test_table_caption_sits_above_the_table_and_stays_muted():
    css = _reader_css()
    rule = _rule(css, 'caption')
    assert rule is not None, 'reader.css must style a table caption'
    decls = _decls(rule)
    assert decls.get('caption-side') == 'top'
    assert decls.get('text-align') == 'left'
    assert '--lf-text-muted' in decls.get('color', '')


def test_body_rows_get_a_hover_surface_without_touching_the_header():
    css = _reader_css()
    rule = _rule(css, 'tbody tr:hover')
    assert rule is not None, 'reader.css must highlight the hovered body row'
    decls = _decls(rule)
    assert 'var(' in decls.get('background', ''), \
        'the hover surface must come from a token so dark mode stays readable'


def test_badge_needs_no_script_and_no_inline_style():
    """The reader strips scripts, so the affordance must be CSS-only."""
    html = rich_markdown.render(BADGE_MD)
    assert '<script' not in html
    assert 'style=' not in html

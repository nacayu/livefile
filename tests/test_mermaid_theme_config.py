"""The Mermaid theme config must reach mermaid-cli, not the puppeteer config.

Regression test for the bug where `-p` (puppeteer config) was used for the
Mermaid config, so `theme`/`themeVariables` never applied and every diagram
rendered with the default look.
"""
import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import mermaid_diagrams  # noqa: E402

REPO_CONFIG = Path(__file__).resolve().parents[1] / 'mermaid.config.json'


def test_repo_theme_config_is_valid_json_with_the_keys_the_renderer_relies_on():
    config = json.loads(REPO_CONFIG.read_text(encoding='utf-8'))
    # `base` is the only theme that themeVariables can fully restyle.
    assert config['theme'] == 'base'
    assert config['look'] == 'classic'
    # 12.x deprecates flowchart.htmlLabels and lets the root key win.
    assert config['htmlLabels'] is False
    assert 'htmlLabels' not in config['flowchart']
    assert config['flowchart']['curve'] == 'rounded'
    assert config['themeVariables']['background'] == '#ffffff'


def test_render_passes_the_theme_config_with_c_and_keeps_puppeteer_on_p(tmp_path, monkeypatch):
    """The Mermaid config goes to -c; -p stays the puppeteer config."""
    command = tmp_path / 'mmdc'
    command.write_text('#!/bin/sh\n', encoding='utf-8')
    command.chmod(0o755)
    theme = tmp_path / 'mermaid.config.json'
    theme.write_text(REPO_CONFIG.read_text(encoding='utf-8'), encoding='utf-8')
    puppeteer = tmp_path / 'config.json'
    puppeteer.write_text('{"executablePath":"/usr/bin/google-chrome"}', encoding='utf-8')

    monkeypatch.setenv('LIVEFILE_MMDC', str(command))
    monkeypatch.setenv('LIVEFILE_MMDC_CONFIG', str(theme))
    monkeypatch.setenv('LIVEFILE_MERMAID_CACHE', str(tmp_path / 'cache'))
    monkeypatch.setenv('LIVEFILE_MMDC_PUPPETEER', str(puppeteer))

    seen = {}

    def fake_run(argv, **kwargs):
        seen['argv'] = list(argv)
        out = Path(argv[argv.index('-o') + 1])
        out.write_bytes(b'<svg xmlns="http://www.w3.org/2000/svg"><text>x</text></svg>')
        class Done:
            returncode = 0
        return Done()

    monkeypatch.setattr(mermaid_diagrams.subprocess, 'run', fake_run)
    assert mermaid_diagrams.render('flowchart LR\n  A-->B') is not None

    argv = seen['argv']
    assert '-c' in argv, 'the Mermaid theme config must be passed with -c'
    assert argv[argv.index('-c') + 1] == str(theme)
    assert '-p' in argv, 'puppeteer still needs its own config'
    assert argv[argv.index('-p') + 1] == str(puppeteer)
    # The default renderer embeds fonts as base64 @font-face, which the SVG
    # sanitizer drops, so ~80% of every diagram was wasted bytes.
    assert '--no-font-embed' in argv


def test_changing_the_theme_config_invalidates_the_cache(tmp_path, monkeypatch):
    """The cache key must cover the theme config, or old SVGs never refresh."""
    command = tmp_path / 'mmdc'
    command.write_text('#!/bin/sh\n', encoding='utf-8')
    command.chmod(0o755)
    theme = tmp_path / 'mermaid.config.json'
    theme.write_text(REPO_CONFIG.read_text(encoding='utf-8'), encoding='utf-8')
    puppeteer = tmp_path / 'config.json'
    puppeteer.write_text('{}', encoding='utf-8')

    monkeypatch.setenv('LIVEFILE_MMDC', str(command))
    monkeypatch.setenv('LIVEFILE_MMDC_CONFIG', str(theme))
    monkeypatch.setenv('LIVEFILE_MERMAID_CACHE', str(tmp_path / 'cache'))
    monkeypatch.setenv('LIVEFILE_MMDC_PUPPETEER', str(puppeteer))

    calls = []

    def fake_run(argv, **kwargs):
        calls.append(list(argv))
        out = Path(argv[argv.index('-o') + 1])
        out.write_bytes(b'<svg xmlns="http://www.w3.org/2000/svg"><text>x</text></svg>')
        class Done:
            returncode = 0
        return Done()

    monkeypatch.setattr(mermaid_diagrams.subprocess, 'run', fake_run)
    source = 'flowchart LR\n  A-->B'
    first = mermaid_diagrams.render(source)
    assert first is not None
    assert mermaid_diagrams.render(source) == first, 'identical input must hit the cache'
    assert len(calls) == 1, 'the second identical render must not shell out'

    restyled = json.loads(REPO_CONFIG.read_text(encoding='utf-8'))
    restyled['themeVariables']['primaryColor'] = '#eef2ff'
    theme.write_text(json.dumps(restyled), encoding='utf-8')
    second = mermaid_diagrams.render(source)
    assert second != first, 'a restyled theme must produce a new cache key'
    assert len(calls) == 2, 'the restyled theme must actually re-render'


def test_render_without_a_puppeteer_config_still_works(tmp_path, monkeypatch):
    """The puppeteer config is optional; its absence must not disable rendering."""
    command = tmp_path / 'mmdc'
    command.write_text('#!/bin/sh\n', encoding='utf-8')
    command.chmod(0o755)
    theme = tmp_path / 'mermaid.config.json'
    theme.write_text(REPO_CONFIG.read_text(encoding='utf-8'), encoding='utf-8')
    missing = tmp_path / 'absent.json'

    monkeypatch.setenv('LIVEFILE_MMDC', str(command))
    monkeypatch.setenv('LIVEFILE_MMDC_CONFIG', str(theme))
    monkeypatch.setenv('LIVEFILE_MERMAID_CACHE', str(tmp_path / 'cache'))
    monkeypatch.setenv('LIVEFILE_MMDC_PUPPETEER', str(missing))

    seen = {}

    def fake_run(argv, **kwargs):
        seen['argv'] = list(argv)
        out = Path(argv[argv.index('-o') + 1])
        out.write_bytes(b'<svg xmlns="http://www.w3.org/2000/svg"><text>x</text></svg>')
        class Done:
            returncode = 0
        return Done()

    monkeypatch.setattr(mermaid_diagrams.subprocess, 'run', fake_run)
    assert mermaid_diagrams.render('flowchart LR\n  A-->B') is not None
    assert '-p' not in seen['argv'], 'a missing puppeteer config must be omitted, not passed'
    assert '-c' in seen['argv']

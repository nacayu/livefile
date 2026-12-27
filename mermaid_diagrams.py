"""Render Mermaid fences to cached SVG with the local mermaid-cli install.

The SVG is a disposable cache keyed by the diagram source; the Markdown file
remains the only source of truth. Rendering never happens during asset scans.
"""

import hashlib
import os
import re
import subprocess
import tempfile
from pathlib import Path

RENDERER_VERSION = '12.2.0+intrinsic1.5+theme1'
MAX_SVG_BYTES = 8 * 1024 * 1024
TIMEOUT_SECONDS = 30
SHA_RE = re.compile(r'^[0-9a-f]{64}$')
SVG_SIZE_SCALE = 1.5
DEFAULT_ROOT = Path.home() / '.local' / 'share' / 'livefile' / 'mermaid'
# The house theme lives with the code, so a checkout always renders the same
# way. LIVEFILE_MMDC_CONFIG overrides it for experiments.
REPO_CONFIG = Path(__file__).resolve().with_name('mermaid.config.json')


def _cache_dir():
    configured = os.environ.get('LIVEFILE_MERMAID_CACHE')
    if configured:
        return Path(configured)
    xdg = os.environ.get('XDG_CACHE_HOME')
    base = Path(xdg) if xdg else Path.home() / '.cache'
    return base / 'livefile' / 'mermaid'


def _command():
    return Path(os.environ.get('LIVEFILE_MMDC', str(DEFAULT_ROOT / 'mmdc')))


def _config():
    """The Mermaid theme config. This is mermaid-cli's -c, never -p."""
    return Path(os.environ.get('LIVEFILE_MMDC_CONFIG', str(REPO_CONFIG)))


def _puppeteer_config():
    """The browser config for mermaid-cli (-p). Optional: absent means omitted."""
    return Path(os.environ.get('LIVEFILE_MMDC_PUPPETEER', str(DEFAULT_ROOT / 'config.json')))


def _config_digest():
    """Hash the theme config so restyling invalidates cached SVGs."""
    try:
        return hashlib.sha256(_config().read_bytes()).hexdigest()
    except OSError:
        return 'absent'


def cached_svg(sha):
    if not SHA_RE.match(sha or ''):
        return None
    path = _cache_dir() / (sha + '.svg')
    try:
        if path.is_file() and 0 < path.stat().st_size <= MAX_SVG_BYTES:
            return path
    except OSError:
        return None
    return None


def inline_svg(sha, scope):
    """Return the cached SVG for ``sha`` as a safe inline SVG string, or None.

    The returned SVG has a unique ``scope`` id prefix, a whitelisted element and
    attribute set, scoped CSS and no external references. Failure (missing cache,
    unsafe or unparsable SVG) returns None so the caller can fall back to source.
    """
    path = cached_svg(sha)
    if path is None:
        return None
    try:
        text = path.read_text(encoding='utf-8')
    except (OSError, UnicodeDecodeError):
        return None
    try:
        import mermaid_svg
    except ImportError:  # pragma: no cover - keeps Markdown rendering usable
        return None
    return mermaid_svg.prepare_inline_svg(text, scope, sha)


def available():
    """Return whether the local mermaid-cli and its config are installed."""
    command, config = _command(), _config()
    return command.is_file() and config.is_file()


def render(source):
    """Return the cached SVG hash, or None when rendering fails."""
    source = (source or '').strip()
    if not source:
        return None
    if not available():
        return None
    command, config = _command(), _config()
    puppeteer = _puppeteer_config()
    # The theme config content is part of the key: restyling must re-render.
    sha = hashlib.sha256('\0'.join(
        [RENDERER_VERSION, _config_digest(), source]).encode('utf-8')).hexdigest()
    if cached_svg(sha):
        return sha
    cache = _cache_dir()
    try:
        cache.mkdir(parents=True, exist_ok=True)
    except OSError:
        return None
    with tempfile.TemporaryDirectory(prefix='render-', dir=cache) as temporary:
        work = Path(temporary)
        source_path, output_path = work / 'diagram.mmd', work / 'diagram.svg'
        data = None
        # -c is the Mermaid config (theme, themeVariables); -p is the browser
        # config. Passing the theme with -p silently keeps the default look.
        argv = [str(command), '-i', str(source_path), '-o', str(output_path),
                '-c', str(config)]
        if puppeteer.is_file():
            argv += ['-p', str(puppeteer)]
        # Without this, mermaid-cli embeds fonts as base64 @font-face, which the
        # SVG sanitizer drops, so most of every diagram is wasted bytes.
        argv += ['-b', 'white', '--no-font-embed', '--quiet']
        for attempt in range(2):
            try:
                source_path.write_text(source + '\n', encoding='utf-8')
                completed = subprocess.run(
                    argv, cwd=str(work), capture_output=True, timeout=TIMEOUT_SECONDS,
                )
                if completed.returncode == 0 and output_path.is_file():
                    data = output_path.read_bytes()
            except (OSError, subprocess.TimeoutExpired):
                data = None
            if data and len(data) <= MAX_SVG_BYTES and b'<svg' in data[:1024]:
                break
            data = None
            if attempt == 0 and output_path.exists():
                try:
                    output_path.unlink()
                except OSError:
                    pass
        if not data:
            return None
        temporary_target = cache / (sha + '.tmp')
        try:
            temporary_target.write_bytes(data)
            os.replace(temporary_target, cache / (sha + '.svg'))
        except OSError:
            try:
                temporary_target.unlink()
            except OSError:
                pass
            return None
    return sha

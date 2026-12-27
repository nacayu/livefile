# Server-side Mermaid — design

## Renderer

- `@mermaid-js/mermaid-cli` 12.2.0 installed outside the repo at `~/.local/share/livefile/mermaid`, invoked through a wrapper with absolute Node (`~/.nvm/.../node`) and system Chrome.
- Config: `{"executablePath":"/usr/bin/google-chrome","args":["--no-sandbox"],"flowchart":{"htmlLabels":false}}`.
- `LIVEFILE_MMDC` and `LIVEFILE_MERMAID_CACHE` override defaults. Cache defaults to `$XDG_CACHE_HOME/livefile/mermaid` or `~/.cache/livefile/mermaid`.

## Pipeline

1. `rich_markdown.render(text, render_diagrams=True)` uses a superfences custom fence for `mermaid`.
2. Success: emit `<div class="mermaid-block"><img class="mermaid-diagram" data-mermaid-sha="…" alt="Mermaid 图表"><pre class="mermaid-source" hidden><code class="language-mermaid">source</code></pre></div>`. The image adds no text; the hidden source keeps `body.textContent` identical to the old code block.
3. Failure: emit the same block without the image, with `mermaid-fallback` class; CSS shows a failure notice.
4. `rewrite_html` sets `src="/diagram/<sha>.svg"` after asset rewriting (otherwise `asset_link` blanks it).
5. `GET /diagram/<sha>.svg` validates a 64-hex hash and serves the cached SVG with `image/svg+xml`, immutable caching, `nosniff`, and a sandbox CSP.
6. Cache key: SHA-256 of source + renderer version + config signature. Atomic temp-file replace; cap file size; deleting the cache is safe.
7. Asset scanning calls `html_for(..., render_diagrams=False)` so publishing never launches Chrome.

## Boundaries

- Ordinary `.md` previews only; issue cards unchanged.
- No inline SVG (would add text and shift anchors), no external `mermaid.ink`/Kroki, no client scripts, no derived files beside the source.
- Mermaid source remains the only source of truth; SVG is a disposable cache.

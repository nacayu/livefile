# Server-side Mermaid — implementation plan

- [x] Add `mermaid_diagrams.py` (render, cache, serve lookup, failure).
- [x] Add custom Mermaid fence to `rich_markdown.py`; add `render_diagrams` flag.
- [x] Set `data-mermaid-sha` image `src` in `rewrite_html`; add `/diagram/<sha>.svg` route and CSP/caching headers.
- [x] Enable diagram rendering only in the `/render` path, not asset scanning.
- [x] Add tests for success, cache, failure fallback, hidden source/text invariance, route headers, and scan-time non-rendering.
- [x] Browser-verify a valid and an invalid diagram at 1440/390.
- [ ] Merge via PR; restart service and verify live.

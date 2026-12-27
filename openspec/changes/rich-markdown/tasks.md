# Richer Markdown — implementation plan

**Goal:** Enable richer server-side Markdown syntax without scripts.

- [x] Add `rich_markdown.py` with extensions and MathML postprocessing.
- [x] Switch ordinary `.md` `html_for()` to the new renderer with a legacy fallback if imports are unavailable.
- [x] Bump `Markdown` to 3.7 and add `pymdown-extensions`, `latex2mathml`, `PyYAML` to requirements, lock and third-party notices.
- [x] Add tests for task lists, footnotes, definition lists, math MathML, fallback, Mermaid-as-code and legacy tables/code.
- [x] Run the corpus text-content diff and comment-anchor check; record results.
- [ ] Merge to `main` only after the diff is reviewed.

# Richer Markdown — design

## Decision

Keep Python-Markdown as the parser and add `pymdown-extensions`. This preserves the current output family and avoids a full re-parse of the corpus that a switch to `markdown-it-py` would cause.

## Extensions

`tables`, `sane_lists`, `def_list`, `footnotes`,
`pymdownx.tasklist` (`custom_checkbox`), `pymdownx.arithmatex` (`generic`, no preview),
`pymdownx.superfences`. `pymdownx.superfences` replaces `fenced_code`.

Task-list checkboxes are disabled HTML inputs, so the reader iframe stays script-free.
Math is converted server-side by `latex2mathml` from arithmatex's `\(...\)`/`\[...\]`
wrappers to MathML. Failure keeps the original arithmatex wrapper.

## Boundaries

- Ordinary `.md` previews only. Issue cards keep their existing Markdown call and custom checkbox preprocessing.
- No source edits, aliases, DB changes, comment data changes or iframe sandbox changes.
- Mermaid fences stay code in phase 1; Mermaid needs a separate server-side renderer and cache.
- No client-side scripts or external CDN.

## Anchor risk

task lists, footnotes, definition lists and math change rendered text for documents that use them; Markdown 3.4.4→3.7 may change edge cases in existing documents. Before rollout, compare `body.textContent` under old and new renderers for repository `.md` files and check existing comments whose anchors no longer match. `source_hash` is unchanged by a renderer upgrade, so failures surface as "原文已变化".

## Verification

- Unit tests for every new syntax and for a failed math conversion fallback.
- Existing delivery tests keep passing.
- A corpus text-content diff and a comment-anchor check are recorded before merging to `main`.

# Richer Markdown for ordinary `.md` previews

## Why

The shared reader renders Markdown with only tables, fenced code and sane lists. Task lists, footnotes, definition lists, math and richer fences do not render, and Mermaid fences stay as code.

## Scope (phase 1)

Upgrade the server-side Markdown renderer for ordinary `.md` previews to Python-Markdown 3.7 with pymdown extensions: task lists, footnotes, definition lists, attribute lists, md-in-html, superfences, and server-side LaTeX-to-MathML. Mermaid rendering is out of scope for this phase; Mermaid fences remain code blocks.

## Acceptance

- Tables, fenced code and existing lists keep working.
- Task lists render as disabled checkboxes without scripts; footnotes, definition lists and math (MathML, no scripts) render.
- Markdown sources, aliases, comments and the iframe sandbox are unchanged.
- Requirements, lock file and third-party notices list the new packages.
- Existing comments whose text changes under the richer syntax are identified by a text-content diff before rollout.

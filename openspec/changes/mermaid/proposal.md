# Server-side Mermaid diagrams

## Why

Mermaid fences currently render as code. The reader iframe is script-free, so diagrams need to be rendered server-side.

## Scope

Render ```` ```mermaid ```` fences in ordinary `.md` previews to SVG with `mermaid-cli`, cache by source hash, and serve the cached SVG from a dedicated route. Keep the original Mermaid source in a hidden code block so `body.textContent` and comment anchors are unchanged. On failure, show the source instead.

## Acceptance

- Valid Mermaid fences render as images; the hidden source remains in the DOM.
- Invalid diagrams fall back to source with a visible notice.
- Cached SVG is content-addressed, bounded, and never stored beside the source.
- No client scripts, no external rendering service, no DB rows, no source edits.
- Renderer is not invoked while scanning assets at publish time.

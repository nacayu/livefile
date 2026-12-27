# Shared Markdown heading folding

## Why

Long Markdown documents currently render every section open. Readers must scroll through the full article even when they only need a few sections.

## Scope

Add heading-based section folding to the shared Livefile reader for ordinary `.md` documents only. Sections start expanded. `.markdown`, issue documents, HTML, code/text previews, PDF, directory previews, and other formats remain unchanged.

## Acceptance

- Readers can collapse and expand an individual Markdown section and use global collapse/expand actions from the outline panel.
- The initial state is fully expanded.
- Markdown type detection uses the parsed iframe pathname and accepts only `.md` (case-insensitive), so `.md?mode=review` is still eligible while `.markdown` is excluded.
- Collapsing does not change `doc.body.textContent` or existing text-anchor/comment offsets.
- Outline navigation, same-document iframe fragment links, outer `/view/...#id` deep links, browser find (`beforematch`), and comment “定位原文” reveal the relevant collapsed sections before scrolling. `locate()` opens every collapsed wrapper intersected by the full selected range, not only the range start.
- Browser find reveals nested collapsed sections in Chromium. Where `beforematch` is unsupported, folded content remains hidden from native find until the reader manually expands it.
- Browser and HTTP verification use an isolated app and disposable database; do not issue test reads against the shared Livefile database because `/view` GET updates document-open counters.
- Non-Markdown previews are unaffected; no template, parent layout CSS, service, database, or document source changes are required.

# Shared Markdown heading folding — design

## Intent and approval basis

The shared Livefile reader should make long ordinary Markdown documents easier to scan without changing their source or invalidating comments. The user selected the shared reader, all sections expanded by default, and ordinary Markdown only; the previously agreed implementation boundary is `static/view.js`, `static/reader.css`, and reader interaction tests, preserving unrelated dirty changes in the original worktree.

## Scope and type detection

Enable folding only when all of these conditions hold:

1. The outer reader's `preview_kind` is `text`.
2. The parsed iframe URL's `pathname` ends in `.md` (case-insensitive); `.markdown` is excluded. Query strings such as `?mode=review` do not affect the check.
3. The rendered iframe document does not contain the server markers `data-file-preview-style` or `data-issue-style`.

This is ordinary `.md` Markdown as rendered by Livefile. `.markdown`, issue Markdown, HTML, and code/text previews are excluded. Do not modify `server.py`, `templates/view.html`, `static/view.css`, or Markdown sources to add a marker.

## Section model and controls

- Decorate `h1`–`h4` headings that own following content. A heading's content ends at the next heading of the same or a higher level; nested lower-level headings and their content belong to the parent section.
- Keep the heading itself visible and add an empty native `button.reader-fold-toggle` beside it. The button uses `aria-expanded`, `aria-controls`, and a dynamic `aria-label`; CSS pseudo-elements draw the expanded/collapsed indicator. The button contains no text node.
- Group the following nodes in a generated `.reader-fold-body` wrapper. The wrapper adds no text and has a stable generated ID. Initially it has no `hidden` attribute.
- Add native `#outline-fold-all` (“全部折叠”) and `#outline-expand-all` (“全部展开”) buttons dynamically to the existing outline panel; do not add buttons to the crowded outer topbar or change the template. “全部折叠” closes `h2`–`h4` sections while leaving the `h1` section body and top-level headings visible as a document skeleton; “全部展开” opens every section. Expanding a parent restores the nested sections' own states.
- Keep controls visible without hover, preserve focus-visible feedback, and provide at least a 40×40px touch target at the mobile breakpoint.

## Hidden state, navigation, and comments

- A collapsed section uses `hidden="until-found"`; do not replace this with a CSS `display:none` rule. In browsers that support `beforematch`, expand the matching section and every collapsed ancestor. In browsers without `beforematch`, the native find UI cannot reveal folded text; readers must first expand the section manually. Do not claim cross-browser native-find support.
- **Outline navigation:** reveal collapsed ancestors and the target heading's own section body before scrolling, because selecting a row means “go read this section.”
- **Iframe fragment links:** intercept same-document fragment clicks in the iframe before the browser's default scroll, reveal the target's collapsed ancestors, and allow the browser to perform its normal fragment navigation. Also handle iframe `hashchange` for programmatic changes.
- **Outer deep links:** the parent `/view/<alias>#id` and iframe `/render/<id>/<name>#id` are separate URLs. On iframe load, resolve an initial outer-page hash against the iframe document; listen for later outer `hashchange` events and reveal/scroll the matching iframe target. If no iframe element has that ID, leave the page unchanged. Test initial parent hash, changed parent hash, and iframe-local fragment navigation as separate cases.
- **Comment locate:** `locate()` resolves the full text `Range`. Before applying the selection or scrolling, reveal every collapsed `.reader-fold-body` that intersects any part of the range, including a range that starts outside a collapsed section and ends inside it (or crosses several sections). `trackOutline()` ignores headings inside collapsed wrappers.
- Fold controls are empty buttons and wrappers contain no text. Assert that folding setup leaves `doc.body.textContent` byte-for-byte equal to its pre-setup value; comment anchors, selection ranges, highlights, source hashes, and the comments API remain unchanged.
- If collapsing hides an active selection, dismiss the selection popover and clear the selection so no comment action floats over hidden text.

## Compatibility and non-goals

- The feature is reader-only: no source Markdown edits, `<details>` rewriting, service restart, database migration, comment mutation, or persisted per-document fold state.
- Default expansion is deterministic on every load; user toggles are page-local.
- No folding for `.markdown`, issue cards, HTML, code/text, PDF, video, archives, downloads, or directories.
- Do not change the already-dirty `templates/view.html`, `static/view.css`, `server.py`, or unrelated files in `<repo>`.

## Verification

1. In jsdom, verify default expanded state, per-heading toggle and nested state behavior, global controls, ARIA state, empty control text, and `doc.body.textContent` invariance.
2. Verify outline jumps, iframe-local fragments, initial and changed outer hashes, and `locate()` ranges that cross into a collapsed section; verify outline tracking skips hidden headings.
3. In a real Chromium browser, collapse two nested sections, invoke native find-in-page for unique text inside the inner section, and verify `beforematch` expands both ancestors and reveals the match. Record that browsers without `beforematch` require manual expansion before native find can see folded text.
4. Verify ordinary `.md` activates folding, including `.md?mode=review` and uppercase `.MD`; `.markdown`, issue, HTML, code, and legacy non-Markdown cases do not.
5. Run `NODE_PATH=<path-to-node_modules> node tests/test_reader_ui.js` and the focused Python reader/style tests.
6. Run browser and HTTP checks against an isolated Livefile instance backed by a disposable database and temporary Markdown fixtures. The `/view` route calls `lifecycle.touch()` on GET, so do not use the shared service/database for test browsing.
7. Inspect the isolated reader at 1440×900 and 390×844, including collapse/expand, outline jump, both fragment flows, nested native find, comment locate/highlight, and no horizontal overflow. Confirm `/view` and `/render` return 200 and the served Markdown body text remains unchanged.

## File boundary

- Modify: `static/view.js`, `static/reader.css`, `tests/test_reader_ui.js`.
- No production changes to templates, parent `view.css`, server routes, comment storage, or source documents.

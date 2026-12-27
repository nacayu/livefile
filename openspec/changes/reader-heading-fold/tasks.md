# Shared Markdown heading folding — implementation plan

> For agentic workers: execute tasks in order; use the isolated worktree and preserve the user's unrelated changes in `<repo>`.

**Goal:** Add reader-only heading folding to ordinary `.md` documents while preserving source text and comment anchors.
**Architecture:** The parent reader detects ordinary Markdown from `preview_kind`, the parsed iframe pathname, and render stylesheet markers. `static/view.js` groups Markdown block siblings beneath headings, adds empty accessible toggle buttons and controls, and opens collapsed sections before navigation or comment selection. `static/reader.css` styles iframe controls; no server, template, outer layout CSS, or document source changes.
**Tech Stack:** Flask-served JavaScript/CSS, jsdom interaction tests, pytest style-contract tests, Chromium via `agent-browser` for isolated visual/browser checks.

---

### Task 1: RED tests for type detection and basic folding

**Files:**
- Modify: `tests/test_reader_ui.js`

- [x] Extend the test reader fixture with selectable document name, iframe URL/query, preview kind, and Markdown body while preserving existing template/legacy-template coverage.
- [x] Add independent gate tests: `preview_kind !== 'text'` disables folding even for `.md`; a `.md` pathname with `data-issue-style` is excluded; a `.md` pathname with `data-file-preview-style` is excluded; HTML, code, and legacy non-Markdown paths are excluded. Verify `.md`, uppercase `.MD`, and `.md?mode=review` are eligible while `.markdown` is excluded.
- [x] Add assertions for initially expanded sections; per-heading collapse/expand and ARIA state; nested state restoration; global collapse/expand controls; the h1 heading **and its section body** remaining visible after Collapse All; empty fold-button text; and unchanged `doc.body.textContent` before/after setup and toggles.
- [x] Add reader stylesheet contract assertions that the mobile `.reader-fold-toggle` hit target is at least 40×40px and no author rule forces `display:none` on `[hidden="until-found"]` sections.
- [x] Run `NODE_PATH=<path-to-node_modules> node tests/test_reader_ui.js`.
- [x] Confirm RED is an assertion failure for missing heading-fold behavior, not a harness or module error.

### Task 2: GREEN implementation for detection, grouping, controls, and styles

**Files:**
- Modify: `static/view.js`
- Modify: `static/reader.css`
- Test: `tests/test_reader_ui.js`

- [x] Require all three type gates: outer `preview_kind === 'text'`; parsed iframe `pathname` has a case-insensitive `.md` suffix (ignore the query; exclude `.markdown`); and neither `data-file-preview-style` nor `data-issue-style` is present.
- [x] Build h1–h4 section wrappers without adding/removing/reordering text; add empty native heading buttons with `aria-expanded`, `aria-controls`, and dynamic labels.
- [x] Add global “全部折叠” and “全部展开” buttons to the existing outline panel through `view.js`, without editing `templates/view.html` or `static/view.css`.
- [x] Implement nested state restoration and keep h1 headings visible in the global collapsed outline; only heading-level wrappers use `hidden="until-found"`.
- [x] Style the heading controls in `reader.css`, including visible default indicators, keyboard focus, dark theme, and a ≥40×40px heading-toggle hit target on narrow viewports. Do not add a CSS rule that forces `display:none` on `hidden="until-found"`.
- [x] Re-run the focused Node test and confirm GREEN; re-run the same test against `tests/fixtures/legacy_view.html` to verify legacy layout compatibility.

### Task 3: RED tests for navigation, native find, and comment ranges

**Files:**
- Modify: `tests/test_reader_ui.js`

- [x] Add tests that outline selection expands the target heading and its collapsed ancestors before scrolling.
- [x] Add separate tests for iframe-local fragment clicks, iframe `hashchange`, initial outer `/view/...#id`, and later outer `hashchange`; a missing outer-hash target must leave the iframe unchanged.
- [x] Add a nested `beforematch` event test proving the matched wrapper and collapsed ancestors become expanded and their buttons report the state.
- [x] Add a no-`beforematch` fallback test: a section remains folded until the reader manually activates its heading button, then opens without an exception.
- [x] Add an active-selection test: collapsing the section containing the current selection hides `#selection-popover` and clears the iframe selection.
- [x] Add a comment `locate()` test whose resolved range starts outside a collapsed wrapper and ends inside it, plus a range crossing multiple wrappers; all intersecting wrappers must open before selection and scroll.
- [x] Add an outline tracking assertion that a heading inside a collapsed wrapper is excluded.
- [x] Run the focused Node test and confirm RED fails on the missing navigation/find/locate behavior.

### Task 4: GREEN implementation for navigation and comment integration

**Files:**
- Modify: `static/view.js`
- Test: `tests/test_reader_ui.js`

- [x] Add one helper that reveals the target's collapsed ancestor wrappers and, when navigating to a heading, its own section body.
- [x] Call it before outline scrolling, iframe fragment navigation, iframe hash changes, initial and changed outer hashes, and before `locate()` applies the selection.
- [x] For `locate()`, open every collapsed wrapper intersecting the full resolved `Range`, not only the range start.
- [x] Listen for `beforematch` and synchronize ancestor buttons; rely on the RED fallback test for manual expansion in browsers without native support.
- [x] Ensure `trackOutline()` ignores headings under any collapsed wrapper; make the active-selection test pass by hiding the popover and clearing the selection on collapse.
- [x] Re-run the focused Node test and confirm GREEN, including unchanged `doc.body.textContent` and comment anchor offsets.

### Task 5: Focused regression suite and isolated real-browser verification

**Files:**
- No production file changes expected. If a test reveals a defect, add a failing regression test before fixing it in Tasks 2 or 4.
- Update the reflection record for this change in the repository's review notes.

- [x] Run `NODE_PATH=<path-to-node_modules> node tests/test_reader_ui.js`.
- [x] Run `PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -p no:cacheprovider -q tests/test_reader_ux.py tests/test_style_guard.py tests/test_unified_style.py`.
- [x] Create a temporary run directory; fail if the chosen port is already listening. Use the same explicit disposable DB for both commands: `python3.10 server.py --db "$DB" publish <repo>/fixture.md --type document --host 127.0.0.1 --port 5101 --alias reader-fold/fixture.md --title 'Reader fold verification' --project 'Livefile test' --category 'Reader'`, then launch `python3.10 server.py --db "$DB" serve --host 127.0.0.1 --port 5101 --public-url http://127.0.0.1:5101`. Bind to loopback for the local browser. Save only this child PID and stop only that PID with `kill "$SERVER_PID"; wait "$SERVER_PID"`; never kill a process found by port. Never use the shared Livefile DB because `/view` GET updates lifecycle counters.
- [x] In the same disposable DB, publish a temporary `.md` fixture containing stable `h1`/`h2`/`h3` IDs, a same-document fragment link, unique text under two nested folds, and an anchor paragraph for a disposable comment; create a test comment only in this DB. Keep an unchanged `.md` fixture with image assets in the same isolated DB for checking asset loading.
- [ ] In a real Chromium browser at 1440×900, open the fixture, collapse two nested ancestors with their native heading buttons, and drive the browser's native Find bar for a unique text inside the inner section. Confirm both ancestors report `aria-expanded="true"` and the match is visible. Record the browser version and exact commands; a synthetic `beforematch` event is not evidence of native Find.
- [x] Use Chromium at 1440×900 and 390×844 to verify default-expanded state, heading hit targets, global controls, nested folds, outline jump, native find inside two collapsed ancestors, iframe/outer hashes, comment locate/highlight, and no horizontal overflow.
- [x] Confirm isolated `/view` and `/render` return 200 and all fixture image assets load; verify document `body.textContent` and source SHA-256 are unchanged.
- [ ] Update the reflection with the observed behavior, verified viewport/browser scope, any untested boundary, and the fact that only `static/view.js`, `static/reader.css`, and tests changed.

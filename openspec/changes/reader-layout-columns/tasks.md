# Reader side panels as layout columns — implementation plan

> For agentic workers: execute the tasks in order; preserve the active live reader and comment data.

**Goal:** Render outline and comments as independent, non-overlapping layout regions at desktop and narrow widths.
**Architecture:** Keep the existing CSS Grid shell and DOM order. Use grid columns on desktop and normal-flow stacked rows below the existing responsive breakpoint. Keep panel visibility controlled by their existing controls.
**Tech Stack:** Flask-served static CSS, browser JavaScript, pytest/tinycss2, existing Node/jsdom reader interaction test, Playwright browser verification.

---

### Task 1: Regression tests

**Files:**
- Modify: `tests/test_reader_ui.js`
- Modify: `tests/test_reader_ux.py`

- [ ] Add JS test that both panels start closed, both toolbar controls are visible for a headed Markdown document, and opening/closing either panel leaves the other panel state unchanged.
- [ ] Add CSS contract test that desktop panel styles use in-flow layout and define independent grid columns, while the narrow breakpoint stacks outline/reading/comments and does not assign fixed positioning to the panels.
- [ ] Run the focused tests and verify they fail against current CSS/JS for the intended behavior.

### Task 2: Minimal implementation

**Files:**
- Modify: `static/view.css`
- Modify: `static/view.js`

- [ ] Remove automatic wide-screen outline opening; initialize it closed and keep its toolbar toggle available while open.
- [ ] Make comments and outline normal grid items on desktop with the appropriate combination of tracks.
- [ ] Stack all visible regions in normal flow at narrow/tablet and mobile sizes; preserve independent controls and internal scrolling.
- [ ] Run the focused tests and then the full unit suites.

### Task 3: Browser verification

- [ ] At 1280 px, verify none/open/comments/outline/both states; confirm panel rectangles do not overlap the reading rectangle and visible content width contracts.
- [ ] At 900 px and 390 px, verify enabled regions stack vertically, page can scroll, and neither panel uses a viewport overlay.
- [ ] Verify existing document aliases still serve and comment count/data remain unchanged.

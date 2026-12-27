# Reader side panels as layout columns

## Intent

Make the document outline and comments panel real layout regions instead of overlays. Both regions are independently opened and closed by their toolbar buttons. The document remains visible in the center and shrinks when a side region is open.

## Current behavior and cause

- Desktop CSS uses a grid for `main`, but `aside` is `position: fixed`; the comments-open grid columns therefore do not own the comments panel and the panel covers the iframe.
- At narrow widths, `aside` remains fixed and the outline is also fixed. Both panels obscure document content instead of participating in layout.
- The outline starts open on wide viewports, and its toolbar toggle is hidden while open, so it is not consistently button-controlled.

## Desired behavior

- Desktop (>1100 CSS px): `main` is a three-column-capable grid: optional outline, reading content, optional comments. Each panel is a normal grid item; opening either reduces the reading column. Both toolbar buttons remain available while their panel is open. Internal close buttons continue to work.
- Narrow/tablet (≤1100 CSS px): enabled regions stack in DOM order: outline, reading, comments. They occupy normal document flow and never cover each other. The reading area keeps a useful viewport height; long panels scroll internally and the page may scroll vertically.
- Mobile (≤760 CSS px): retain compact toolbar and use the same stacked, non-overlay behavior.
- Both outline and comments start closed on all widths. A document without headings has no outline to open.
- Selection-comment behavior, comment data, stale handling, sorting, and image viewer are unchanged.

## Non-goals

- No change to comment storage/API or document aliases.
- No redesign of comment cards or outline contents.
- No service restart, database migration, or GPU/container action.

## Implementation notes

- Change `static/view.css` grid tracks and responsive rules; remove fixed positioning from the outline/comments panels.
- Change `static/view.js` so outline starts closed and the toolbar outline control remains a true toggle while the panel is open.
- Add regression tests for independent toggle state and the CSS layout contract; verify geometry in a real browser at desktop and narrow viewport sizes.

## Approval basis

The user confirmed: comments and outline must each be independently switchable by buttons. The user also accepted the proposed narrow-screen stacking behavior.

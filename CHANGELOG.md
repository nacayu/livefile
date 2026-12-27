# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Resumable chunked uploads: `POST /upload-session` (create or resume),
  `PUT /upload-session/<id>?offset=N` (append one chunk, idempotent for a
  repeated offset), `GET /upload-session/<id>` (how many bytes are stored),
  `POST /upload-session/<id>/finish`, `DELETE /upload-session/<id>`. The web
  uploader (`static/upload.js`) splits a file into 4 MiB chunks, shows a
  progress bar with bytes done/total, retries a failed chunk by asking the
  server for its real offset first, and resumes after a page reload because
  the server hands back the same session for the same name, target and size.
- Uploads accept an explicit document type: `type=requirement|document|file` on
  both the legacy endpoints and the chunked session; empty keeps the previous
  extension-based inference.
- Livefile skill now ships 18 reusable diagram sources, a content-based
  selection guide and three YAML-driven SVG generators (`architecture`,
  `learning-loop`, `tensor-lineage`). Generated figures carry evidence labels,
  accessible descriptions, local horizontal scrolling and unique instance IDs;
  `--into` updates one marked figure in an existing HTML source.
- HTML inline SVG text participates in the documented selection-comment
  workflow. The anchor guard uses the source suffix, so candidate HTML and its
  SVG text are checked without Markdown conversion.

### Fixed

- The anchor guard no longer treats HTML candidates as Markdown. Generated-diagram
  input errors fail without creating an output file; dangling edges, duplicate
  IDs and overlong labels are rejected.

### Added (previous entries)

- A dedicated lost-file inventory at `/lost`, `GET /api/lost` and `lf lost`:
  when an indexed source disappears, the page and JSON keep the original
  absolute path, filename, search root/name, alias and missing age so an agent
  can search the source location. Staged files offer restore once the source
  returns.
- The reader's left document outline is user-resizable: drag the divider, use
  ArrowLeft/ArrowRight when focused, or double-click/Home to restore the 240px
  default. The chosen width persists in localStorage and is clamped to the
  viewport on narrow windows.
- Selecting text now opens a two-action menu: comment and a personal mark
  (画重点). Marks use the same highlight colour as comments, persist per
  browser/document in localStorage, and a click on a mark-only highlight removes
  it. The menu is available to read-only readers too.
- `audit_events` records state-changing actions with the server-side actor
  (renew, comment create/delete, document move); `lf events` prints the trail.
- Per-type tab icons: the document hub gets a circular badge, while a document,
  requirement, shared file and portal page each keep their own favicon.
- The document catalogue groups ranking, staging and lost files behind one
  management menu, and the card view hides the operations-only score/quality
  counters.
- Local login: "remember me" with a signed HttpOnly cookie (30 days by
  default), a `/login` page, `/logout`, and HTTP Basic Auth for scripts. `lf
  init` writes the admin digest, trusted networks, session lifetime and proxy
  handling to one security file.
- Trusted networks bypass the login entirely; `trust_proxy` decides whether
  `X-Real-IP` / `X-Forwarded-For` is used to resolve the client.
- Shared aliases only stay anonymous while the document is `active`; staged or
  archived documents fall back to the login wall. `lf share` maintains the
  public alias list; `lf share --prefix` shares or unshares a whole prefix.
- Login throttling: five failures per IP in ten minutes return 429, and every
  login attempt (ok / failed / blocked) is written to the service journal.
- `lf admin logout-all` rotates the session secret so every issued cookie is
  rejected on the next request, without a restart.
- The login form carries a session-bound CSRF token, so browsers that send
  neither `Origin` nor `Referer` can still sign in.
- `lf mermaid-check FILE|DIR...` lints every Mermaid fence with the reader's own
  renderer: rendering must succeed, flows must be `flowchart LR`, the on-page
  size must stay within the drawing budget, and long edge or node labels are
  reported. Exit 1 blocks publishing. The drawing standard it enforces is in
  `skills/livefile/references/mermaid.md`.
- Directory bundles accept uploads from the web page: `POST /directory-upload/<id>`
  with `files` (multi) and an optional `subdir`, gated by the same-origin check,
  writing only inside the bundle root, renaming collisions instead of overwriting.
- The files view (`/?type=file`) gains an always-visible upload bar. The default
  target creates a new document under the configured upload directory and
  registers an `uploads/<YYYY-MM>/<name>` alias; picking a directory bundle
  instead uploads into that bundle. Directory bundles also get a per-card
  upload chip. Uploading a non-raw file (e.g. `.md`) redirects to the new
  document's view page instead of reloading the list.
- `templates/directory.html` gains an upload panel (picker, subdirectory field,
  drag-and-drop, status line) backed by `static/directory.js`; the reader's
  iframe keeps its sandbox for every preview except directory bundles, which
  need `allow-scripts` for the panel to work.
- Network hardening: nginx per-IP rate limiting (general/write/render),
  connection limits, request timeouts, tiered body limits, security headers,
  `server_tokens off`, and optional Basic Auth via `lf auth enable USER
  [--random]` / `add` / `disable` / `status`. See `docs/security.md`.
- Application limits: heavy-render concurrency cap, 2GB attachment quota with
  free-disk headroom, orphan-attachment pruning, strict same-origin checks for
  card and staging writes, and constant-time review-token comparison.
- Document type registry (`requirement` / `document` / `file`) with a separate
  `lifecycle_state` (`active` / `staged`) and per-type status models. `publish
  --type` selects the type; existing rows migrate from `doc_type`/`archived_at`.
  Read-only APIs: `GET /api/types`, `GET /api/documents/<id>/status`. See
  `docs/document-types.md`.
- Type-aware catalog and staging (`?type=`), type tabs, per-type tag catalogs
  (`type_tags`, `/api/types/<type>/tags`, `lf tags type-list|type-add`),
  metadata-only move/reclassify (`lf move`, `document_events`), and read-only
  directory bundles (`type=file`, `view=directory`).
- Requirement issue documents (`--type requirement`, legacy `--type issue`):
  compact item cards, a "新建需求" questionnaire that appends one item to the
  master under a lock, refresh/version polling, a read-only issue API, and
  review/evidence rendering.
- Automatic canonical tags for published documents. Tags are inferred from the
  alias path, source path, title, headings and publisher hints; case and
  separator variants collapse to one key. Unknown hints become remembered
  aliases, and `lf tags list` / `lf tags reindex` inspect or rebuild the
  vocabulary.
- First-page previews in the document catalogue. Previews are generated from
  the reader render (HTML/Markdown/text), PDFs, video frames and PPTX slides,
  cached by document id and validated against source mtime/size. Rebuild with
  `lf previews rebuild`; unsupported formats show a file-type placeholder.
- Per-document retention countdown (default 20 days). Opening the reader
  refreshes `last_opened_at`; expired documents move to `/staging` with their
  project/category and tags intact. Restore resets the countdown. Manage with
  `lf lifecycle status|sweep|days|archive|restore`.
- Weighted tag ordering: comments, reader opens and recency, with optional
  manual boost/pin. The catalogue supports `?sort=score|time|name`; `/ranking`
  shows every component for review, `/ranking/tag/<key>` shows the same
  weighted order for the documents under one tag, and `lf ranking` adjusts
  weights. Tag and category scores include staged documents, so staging only
  hides a document and never reorders its tag.
- Right-click menu on document cards: pin to the first position inside the
  current category (with a 📌 marker), move to staging, restore, set the
  per-document countdown, or copy the link.
- Prominent staging entry in the catalogue masthead, plus a dedicated
  `/staging` recycle-bin page with search/filter, per-card restore and a
  bulk "restore all" action.

### Changed

- The proxy no longer routes every `/livefile/` request into one `^~` block.
  That modifier made nginx skip all regex locations for the prefix, so the
  per-route `client_max_body_size` (12m for comment images, the upload limit
  for uploads) was dead code and every request hit the http-level 2m cap. An
  82 MB upload was rejected with a bare 413, which the browser reported as
  "Failed to fetch". Upload routes now have their own regex location with a
  body cap derived from `LIVEFILE_UPLOAD_LIMIT`, a 600s read/send timeout,
  and `PUT` is allowed by the method guard.
- Waitress accepts a request body up to the app's per-file limit instead of a
  fixed 16MB, and its channel timeout is 600s so a slow upload is not cut off
  mid-file.
- Comment threads render as separate cards with a per-author accent stripe and
  avatar tone; the collapsed summary shows the author, and replies use tinted
  sub-cards so different comments are visually distinguishable.
- A document archived with `archive_reason=merged-into:<document_id>` serves
  reads and comments from the canonical target; old document URLs continue to
  work.
- Directory bundles now open directly from the file catalogue. The directory
  page exposes `文件`, `文档中心` and `阅读页` navigation, and directory file
  links open in a new tab instead of trapping the reader inside the embedded
  frame.
- Document moves record the verified server-side identity; a request-supplied
  `actor` is ignored.
- `document` type default retention is now 20 days (was 60); `file` stays at
  20 days and `requirement` remains non-expiring (`expiry_days=0`). The new
  default only applies to newly published or reclassified documents, so existing
  `document` rows keep their stored `expiry_days` until they are explicitly
  backfilled to 20 days.

### Fixed

- Write rate limits charge the proxy-aware client IP instead of the socket
  address.
- Write actions are logged as `write` in `access_log` instead of being recorded
  as reads.

## [0.1.0] - 2026-11-06

### Added

- Initial public snapshot.

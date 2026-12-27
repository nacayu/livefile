"""Check that a candidate rewrite still resolves every comment anchor.

Runs the reader's own matching rule (static/anchors.js findAnchor) against the
real rendered body text, so a rewrite can be gated before it replaces the source.

Usage:
    python3 anchor_guard.py <candidate.md> [--doc <document_id>] [--json]
Exit code 0 when every anchor resolves, 1 otherwise.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server  # noqa: E402
from bs4 import BeautifulSoup  # noqa: E402

DEFAULT_DB = os.path.expanduser('~/.local/state/lan-document-delivery/hub.sqlite3')


def rendered_body(path: str) -> str:
    """The text the reader matches against: doc.body.textContent of the render."""
    source = Path(path)
    soup = BeautifulSoup(server.html_for(source.read_bytes(), source.suffix), 'html.parser')
    # body.textContent includes CSS text; get_text() deliberately excludes it.
    # Keep style/script bodies so HTML and Markdown guards share one contract.
    for hidden in soup.find_all(hidden=True):
        hidden.extract()
    return soup.body.get_text() if soup.body else soup.get_text()


def find_anchor(text: str, anchor: dict, stale: bool) -> tuple[str, int]:
    """Mirror of static/anchors.js findAnchor. Returns (status, candidate_count)."""
    exact = anchor.get('exact', '')
    if not exact:
        return 'missing', 0
    candidates = []
    pos = text.find(exact)
    while pos != -1 and len(candidates) <= 10000:
        candidates.append(pos)
        pos = text.find(exact, pos + 1)
    if not candidates:
        return 'missing', 0
    if stale and not anchor.get('prefix') and not anchor.get('suffix'):
        return 'unverified', len(candidates)
    matching = candidates
    if stale or len(candidates) > 1:
        pre, suf = anchor.get('prefix', ''), anchor.get('suffix', '')
        matching = [s for s in candidates
                    if text[max(0, s - len(pre)):s] == pre
                    and text[s + len(exact):s + len(exact) + len(suf)] == suf]
    if not matching and stale:
        return 'unverified', len(candidates)
    if len(matching) != 1:
        return 'ambiguous', len(matching)
    return 'ok', 1


def load_anchors(db_path: str, document_id: str) -> list[tuple[int, dict]]:
    conn = sqlite3.connect(db_path)
    try:
        rows = conn.execute(
            "select id, anchor from comments where document_id=? and deleted_at is null "
            "and anchor is not null and parent_id is null order by id",
            (document_id,),
        ).fetchall()
    finally:
        conn.close()
    return [(cid, json.loads(aj)) for cid, aj in rows]


def main(argv=None) -> int:
    # Document ids are base64url and may start with "-", which argparse would
    # otherwise mistake for an option flag.
    args = list(sys.argv[1:] if argv is None else argv)
    for index, value in enumerate(args[:-1]):
        if value == '--doc':
            args[index:index + 2] = ['--doc=' + args[index + 1]]
            break
    ap = argparse.ArgumentParser()
    ap.add_argument('candidate')
    ap.add_argument('--doc', required=True)
    ap.add_argument('--db', default=DEFAULT_DB)
    ap.add_argument('--json', action='store_true')
    ap.add_argument('--waive', action='append', default=[], metavar='ID:REASON',
                    help='accept one lost highlight, with a reason recorded in the output')
    args = ap.parse_args(args)

    waived = {}
    for item in args.waive:
        cid, _, reason = item.partition(':')
        if not cid.isdigit() or not reason.strip():
            print(f'--waive needs ID:REASON, got {item!r}', file=sys.stderr)
            return 2
        waived[int(cid)] = reason.strip()

    body = rendered_body(args.candidate)
    anchors = load_anchors(args.db, args.doc)
    digest = hashlib.sha256(Path(args.candidate).read_bytes()).hexdigest()

    results = []
    for cid, anchor in anchors:
        status, hits = find_anchor(body, anchor, stale=True)
        results.append({'id': cid, 'status': status, 'hits': hits,
                        'exact': anchor.get('exact', '')[:80],
                        'waived': waived.get(cid)})

    by = {}
    for r in results:
        by.setdefault(r['status'], []).append(r['id'])
    broken = {k: v for k, v in by.items() if k != 'ok'}
    unwaived = [r for r in results if r['status'] != 'ok' and not r['waived']]
    waived_rows = [r for r in results if r['status'] != 'ok' and r['waived']]

    if args.json:
        print(json.dumps({'sha256': digest, 'body_chars': len(body),
                          'anchored': len(results), 'by_status': by,
                          'waived': {r['id']: r['waived'] for r in waived_rows},
                          'unwaived': [r['id'] for r in unwaived]}, ensure_ascii=False))
    else:
        print(f'candidate: {args.candidate}')
        print(f'sha256   : {digest[:16]}  body {len(body)} chars')
        print(f'anchored top-level comments: {len(results)}')
        for k in ('ok', 'unverified', 'missing', 'ambiguous'):
            if k in by:
                print(f'  {k:11s} {len(by[k]):3d}  {by[k]}')
        for r in results:
            if r['status'] != 'ok':
                tag = f"  WAIVED: {r['waived']}" if r['waived'] else ''
                print(f"    #{r['id']:3d} {r['status']:11s} hits={r['hits']} "
                      f"exact={r['exact']!r}{tag}")

    if unwaived:
        print('\nFAIL: these anchors would lose their highlight.')
        print('Re-anchor them onto the rewritten text, keep the original wording,')
        print('or pass --waive ID:REASON when losing the highlight is the accepted outcome.')
        return 1
    if waived_rows:
        print(f'\nOK: {len(results) - len(waived_rows)} resolve, '
              f'{len(waived_rows)} waived with a recorded reason.')
        return 0
    print('\nOK: every anchor still resolves.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

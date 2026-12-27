"""One comment_cron run."""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import resource
import shutil
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .config import Config
from .context import ContextBuilder
from .digest import render_digest, write_if_changed
from .preflight import PreflightResult, preflight
from .report import collect_report, render_report_table
from .reviewer import PeerClient, build_prompt, review_items
from .safety import DANGEROUS_REPLY, classify_hint, is_dangerous_thread
from .scanner import Scanner, parse_iso
from .state import StateStore, utcnow


@dataclass
class Options:
    config_path: str | None = None
    dry_run: bool = False
    profile: bool = False
    force: bool = False
    doc: str | None = None
    limit: int | None = None
    bootstrap_days: int | None = None
    retry_failed: bool = False
    ignore_resources: bool = False
    no_peer: bool = False


@dataclass
class RunResult:
    code: int
    stats: dict[str, Any]


def _apply_rlimit(config) -> None:
    try:
        target = int(config.rlimit_as_mb) * 1024 * 1024
        if target <= 0:
            return
        vm_kb = 0
        try:
            with open("/proc/self/status", encoding="utf-8") as handle:
                for line in handle:
                    if line.startswith("VmSize:"):
                        vm_kb = int(line.split()[1])
                        break
        except OSError:
            pass
        if vm_kb and vm_kb * 1024 + 64 * 1024 * 1024 >= target:
            return
        soft, hard = resource.getrlimit(resource.RLIMIT_AS)
        new_soft = target if soft == resource.RLIM_INFINITY else min(soft, target)
        new_hard = hard if hard == resource.RLIM_INFINITY else min(hard, target)
        resource.setrlimit(resource.RLIMIT_AS, (new_soft, new_hard))
    except (ValueError, OSError):
        return


def _acquire_lock(state_dir: Path):
    state_dir.mkdir(parents=True, exist_ok=True)
    handle = open(state_dir / "run.lock", "w")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        return None
    return handle


def _write_last_run(state_dir: Path, stats: dict[str, Any]) -> None:
    try:
        (state_dir / "last_run.json").write_text(
            json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass


def _maybe_prune(store: StateStore, config) -> None:
    last = parse_iso(store.meta_get("last_prune"))
    now = datetime.now(timezone.utc)
    if last is None or (now - last).total_seconds() > 7 * 86400:
        store.prune(int(config.retention_days))
        store.meta_set("last_prune", utcnow())


def _defer_decision(store: StateStore, config, reasons: list[str]) -> str:
    count = int(store.meta_get("consecutive_defers", "0") or "0") + 1
    store.meta_set("consecutive_defers", str(count))
    first = store.meta_get("first_defer_at")
    if not first:
        first = utcnow()
        store.meta_set("first_defer_at", first)
    hard = (r for r in reasons if r.startswith(("cannot open", "missing table", "import audit",
                                                 "livefile venv", "hash test")))
    if list(hard):
        return "defer"
    resource = [r for r in reasons if r.startswith(("load1", "MemAvailable", "disk"))]
    if count >= int(config.max_consecutive_defers) and not resource:
        return "local-only"
    first_dt = parse_iso(first)
    if first_dt and (datetime.now(timezone.utc) - first_dt).total_seconds() >= \
            int(config.stalled_after_hours) * 3600:
        store.mark_stalled()
        return "stalled"
    return "defer"


def _reset_defer(store: StateStore) -> None:
    store.meta_set("consecutive_defers", "0")
    store.meta_set("first_defer_at", "")


def _dangerous_result(item, packet: dict[str, Any]) -> dict[str, Any]:
    signals = (packet.get("local_hint") or {}).get("signals") or []
    return {
        "item_id": f"C{item.root_id}",
        "category": "dangerous",
        "confidence": 1.0,
        "one_line": "超出文档评论安全边界，未执行",
        "reasoning": "本地规则命中：" + ", ".join(signals),
        "reply_draft": DANGEROUS_REPLY,
        "doc_action": {},
        "dev_action": {},
        "risk_flags": signals,
        "open_questions": [],
        "verified": True,
        "verify_errors": [],
    }


def _peer_rss_mb() -> float | None:
    try:
        import subprocess

        output = subprocess.check_output(["ps", "-eo", "rss,cmd"], text=True, timeout=5)
        total = 0
        for line in output.splitlines()[1:]:
            if "peer/profile" in line or "peer.server" in line:
                total += int(line.split(None, 1)[0])
        return round(total / 1024, 1)
    except Exception:
        return None


def _filter_queue(queue: list, options: Options) -> list:
    if options.doc:
        needle = options.doc.lower()

        def matches(item) -> bool:
            alias = (item.alias or {}).get("alias") or ""
            title = (item.alias or {}).get("title") or ""
            return needle in item.document_id.lower() or needle in alias.lower() or needle in title.lower()

        queue = [item for item in queue if matches(item)]
    if options.limit:
        queue = queue[:int(options.limit)]
    return queue


def run_once(config, options: Options, *, peer_client=None,
             preflight_fn: Callable[..., PreflightResult] = preflight,
             scanner_cls=Scanner, digest_writer: Callable[[Path, str], bool] = write_if_changed,
             lock: bool = True, sleeper: Callable[[float], None] = time.sleep) -> RunResult:
    started_wall = time.time()
    started_at = utcnow()
    validation = config.validate()
    if validation:
        return RunResult(1, {"started_at": started_at, "error": "; ".join(validation)})
    state_dir = config.path("state_dir")
    state_dir.mkdir(parents=True, exist_ok=True)
    lock_handle = _acquire_lock(state_dir) if lock and not options.dry_run else None
    if lock and not options.dry_run and lock_handle is None:
        stats = {"started_at": started_at, "error": "another run holds run.lock"}
        _write_last_run(state_dir, stats)
        return RunResult(0, stats)

    temp_dir: str | None = None
    real_state = state_dir / "state.sqlite3"
    if options.dry_run:
        temp_dir = tempfile.mkdtemp(prefix="comment-cron-")
        dry_state = Path(temp_dir) / "state.sqlite3"
        if real_state.exists():
            shutil.copy2(real_state, dry_state)
        store = StateStore(dry_state)
    else:
        store = StateStore(real_state)

    if not options.dry_run:
        _maybe_prune(store, config)

    peer = None if options.no_peer or options.dry_run else (
        peer_client or PeerClient(config.peerctl, config.peer_model,
                                  timeout=int(config.per_call_timeout),
                                  interval=float(config.call_interval_seconds),
                                  sleeper=sleeper))
    try:
        ignore_resources = options.ignore_resources or options.dry_run
        pf = preflight_fn(config, peer_client=peer, check_import=not options.dry_run)
        if ignore_resources:
            pf = PreflightResult(
                ok=not [reason for reason in pf.reasons
                        if not reason.startswith(("load1", "MemAvailable", "disk"))],
                reasons=[reason for reason in pf.reasons
                         if not reason.startswith(("load1", "MemAvailable", "disk"))],
                details=pf.details, public_base=pf.public_base)
        force_local = False
        if not pf.ok:
            if options.dry_run:
                stats = {"started_at": started_at,
                         "error": "preflight: " + "; ".join(pf.reasons),
                         "duration_ms": int((time.time() - started_wall) * 1000)}
                return RunResult(1, stats)
            decision = _defer_decision(store, config, pf.reasons)
            if decision in ("defer", "stalled"):
                report = collect_report(config.livefile_db, config.ai_authors,
                                        config.noise_pattern, real_state)
                stats = {"started_at": started_at,
                         "error": f"preflight({decision}): " + "; ".join(pf.reasons),
                         "report": report,
                         "duration_ms": int((time.time() - started_wall) * 1000)}
                run_id = store.record_run(started_at=started_at, error=stats["error"])
                store.finish_run(run_id, error=stats["error"])
                _write_last_run(state_dir, stats)
                return RunResult(0, stats)
            force_local = True
            peer = None
            pf = PreflightResult(ok=True, reasons=pf.reasons, details=pf.details,
                                 public_base=pf.public_base)

        _reset_defer(store)
        _apply_rlimit(config)
        if options.retry_failed:
            store.retry_failed()
        if not options.dry_run:
            store.release_stalled()

        scanner = scanner_cls(config, store, dangerous_check=is_dangerous_thread)
        scan = scanner.scan()
        queue = _filter_queue(scan.queue(10 ** 9), options)
        queue = queue[:int(options.limit or config.max_items_per_run)]
        if options.force:
            for item in queue:
                store.upsert_thread(item.root_id, reviewed_fp=None, review_state="pending")
                item.reviewed_fp = None

        run_id = 0
        if not options.dry_run:
            run_id = store.record_run(started_at=started_at)

        if options.dry_run:
            builder = ContextBuilder(config, scan.attachments, public_base=pf.public_base)
            packets = {item.root_id: builder.build(item, classify_hint(item.thread))
                       for item in queue}
            prompts = {}
            for start in range(0, len(queue), max(1, int(config.initial_batch_size))):
                batch = queue[start:start + max(1, int(config.initial_batch_size))]
                prompt, _ = build_prompt([packets[item.root_id] for item in batch])
                prompts[f"batch_{start}"] = len(prompt)
            report = collect_report(config.livefile_db, config.ai_authors,
                                    config.noise_pattern, real_state)
            stats = {"dry_run": True, "items": len(queue), "prompts": prompts,
                     "packets": packets, "counts": scan.counts, "report": report,
                     "duration_ms": int((time.time() - started_wall) * 1000)}
            return RunResult(0, stats)

        builder = ContextBuilder(config, scan.attachments, public_base=pf.public_base)
        packets: dict[int, dict[str, Any]] = {}
        for item in queue:
            packets[item.root_id] = builder.build(item, classify_hint(item.thread))

        dangerous = [item for item in queue
                     if (packets[item.root_id].get("local_hint") or {}).get("category") == "dangerous"]
        peer_items = [item for item in queue if item not in dangerous]
        results: dict[int, dict[str, Any]] = {}
        failures: dict[int, str] = {}
        calls = 0
        peer_status = "local-only after defers" if force_local else (
            "local-only" if options.no_peer else "")
        task_ids: list[str] = []
        transport_error = None
        rss_before = _peer_rss_mb() if options.profile else None
        if peer is not None and peer_items:
            date_key = datetime.now(timezone.utc).date().isoformat()
            used = int(store.meta_get(f"peer_calls:{date_key}", "0") or "0")
            remaining = int(config.max_peer_calls_per_day) - used
            if remaining <= 0:
                peer_status = "quota exhausted"
            else:
                outcome = review_items(peer_items, packets, config, peer,
                                       deadline=started_wall + int(config.run_budget_seconds),
                                       sleeper=sleeper,
                                       rss_sampler=_peer_rss_mb,
                                       rss_limit_mb=float(config.peer_rss_delta_limit_mb))
                calls = outcome.calls
                task_ids = outcome.task_ids
                transport_error = outcome.transport_error
                results.update(outcome.results)
                failures.update(outcome.failures)
                if transport_error:
                    peer_status = "reviewer unavailable"
                store.meta_incr(f"peer_calls:{date_key}", calls)
        elif options.no_peer:
            peer_status = "local-only"

        for item in dangerous:
            results[item.root_id] = _dangerous_result(item, packets[item.root_id])
        for root_id, review in results.items():
            item = next((candidate for candidate in queue if candidate.root_id == root_id), None)
            if item is None:
                continue
            is_local = root_id in {entry.root_id for entry in dangerous}
            model = "local" if is_local else config.peer_model
            store.set_reviewed(run_id, root_id, model=model,
                               task_id=None if is_local else (task_ids[0] if task_ids else None),
                               category=str(review.get("category") or "reply"),
                               confidence=float(review.get("confidence") or 0.0),
                               result=review, reviewed_fp=item.seen_fp,
                               prompt_version=str(config.prompt_version),
                               errors=review.get("verify_errors"))
        for root_id, reason in failures.items():
            delta = 0 if str(reason).startswith(("transport", "quota", "busy", "budget exhausted")) else 1
            store.set_review_failed(root_id, str(reason), attempts_delta=delta)

        merged = store.latest_reviews()
        merged.update(results)
        pending_items = [item for item in queue
                         if item.root_id not in results and item.root_id not in failures]
        pending_count = len(pending_items)
        report = collect_report(config.livefile_db, config.ai_authors,
                                config.noise_pattern, real_state)
        content = render_digest(scan, merged, config, peer_status=peer_status,
                                failures=failures, pending_count=pending_count,
                                public_base=pf.public_base, pending_items=pending_items,
                                report=report)
        digest_written = digest_writer(config.path("digest_path"), content)
        rss_after = _peer_rss_mb() if options.profile else None
        stats = {
            "started_at": started_at,
            "duration_ms": int((time.time() - started_wall) * 1000),
            "scanned_docs": scan.counts.get("scanned_docs", 0),
            "open_threads": scan.counts.get("open", 0),
            "new_items": sum(1 for item in queue if item.new or item.changed),
            "backlog": scan.counts.get("backlog", 0),
            "skipped": scan.counts.get("skipped", 0),
            "muted": scan.counts.get("muted", 0),
            "peer_calls": calls,
            "peer_status": peer_status,
            "digest_written": digest_written,
            "pending": pending_count,
            "failures": len(failures),
            "self_doc_unresolved": scan.self_doc_unresolved,
            "report": report,
        }
        if options.profile:
            stats["rss_mb"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
            if rss_before is not None and rss_after is not None:
                stats["peer_rss_delta_mb"] = round(rss_after - rss_before, 1)
        store.finish_run(run_id,
                         scanned_docs=stats["scanned_docs"],
                         open_threads=stats["open_threads"],
                         new_items=stats["new_items"],
                         backlog_count=stats["backlog"],
                         peer_calls=stats["peer_calls"],
                         peer_status=stats["peer_status"],
                         digest_written=int(bool(stats["digest_written"])),
                         error=None)
        _write_last_run(state_dir, stats)
        code = 2 if (failures or pending_count or transport_error) else 0
        return RunResult(code, stats)
    finally:
        store.close()
        if lock_handle is not None:
            lock_handle.close()
        if temp_dir:
            shutil.rmtree(temp_dir, ignore_errors=True)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Scan livefile comments and write a digest.")
    parser.add_argument("--config")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--profile", action="store_true")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--doc")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--bootstrap-days", type=int)
    parser.add_argument("--retry-failed", action="store_true")
    parser.add_argument("--ignore-resources", action="store_true")
    parser.add_argument("--no-peer", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    config = Config.load(args.config)
    if args.bootstrap_days:
        config["bootstrap_days"] = args.bootstrap_days
    if args.limit:
        config["max_items_per_run"] = args.limit
    options = Options(config_path=args.config, dry_run=args.dry_run, profile=args.profile,
                      force=args.force, doc=args.doc, limit=args.limit,
                      bootstrap_days=args.bootstrap_days, retry_failed=args.retry_failed,
                      ignore_resources=args.ignore_resources, no_peer=args.no_peer)
    result = run_once(config, options)
    report = result.stats.pop("report", None)
    if report:
        print(render_report_table(report))
        print()
    print(json.dumps(result.stats, ensure_ascii=False, indent=2))
    return result.code


if __name__ == "__main__":
    raise SystemExit(main())

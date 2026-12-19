"""Discovery: run enabled sources -> cheap filters -> dedupe -> save JD -> create job folders."""
from __future__ import annotations

import json
import re
import time
import traceback
from datetime import datetime, timedelta, timezone

from . import config, store
from .sources import REGISTRY
from .sources.base import Blocked, Listing, location_ok
from . import paths


def title_ok(title: str, s: dict) -> bool:
    t = (title or "").lower()
    # whole-word match that also works for words starting/ending in symbols: .net, c#, c++
    if any(re.search(rf"(?<![a-z0-9]){re.escape(w.lower())}(?![a-z0-9])", t) for w in s.get("exclude_title_words", [])):
        return False
    inc = s.get("include_title_words") or []
    return not inc or any(w.lower() in t for w in inc)


# ---- sites that asked us to slow down: remembered so the next run doesn't knock again too soon --------
def _blocks_file():
    return paths.CACHE / "source_blocks.json"


def _blocked_until(name: str) -> str | None:
    try:
        until = json.loads(_blocks_file().read_text(encoding="utf-8")).get(name, 0)
    except (OSError, ValueError):
        return None
    return datetime.fromtimestamp(until).strftime("%H:%M") if until > time.time() else None


def _set_blocked(name: str, minutes: int) -> str:
    try:
        d = json.loads(_blocks_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    d[name] = time.time() + minutes * 60
    paths.CACHE.mkdir(parents=True, exist_ok=True)
    _blocks_file().write_text(json.dumps(d), encoding="utf-8")
    return datetime.fromtimestamp(d[name]).strftime("%H:%M")


def _too_old(posted: str, max_days: int) -> bool:
    if not posted or not max_days:
        return False
    try:
        dt = datetime.fromisoformat(posted.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt < datetime.now(timezone.utc) - timedelta(days=max_days)
    except ValueError:
        m = re.search(r"(\d+)\+?\s*(day|week|month)", posted.lower())
        if m:
            n = int(m.group(1)) * {"day": 1, "week": 7, "month": 30}[m.group(2)]
            return n > max_days
        return False


def run(limit: int | None = None, only: list[str] | None = None, dry_run: bool = False) -> dict:
    prefs = config.preferences()
    s = prefs["search"]
    if limit is None:  # fill the queue up to what this run may check
        run = store.current_run() or {}
        cap = run.get("check_limit") or config.check_limit(config.good_jobs_target(prefs), prefs)
        queued = sum(1 for j in store.all_jobs() if j["stage"] == store.NEW and j.get("fit_run") != run.get("id"))
        limit = max(0, cap - queued)
    excluded = {config.normalize_company(c) for c in s.get("exclude_companies", [])}
    seen = store.load_seen()
    summary = {"sources": {}, "created": [], "filtered_out": 0, "duplicates": 0, "errors": []}
    if not dry_run:
        store.update_run(phase="discovery")

    candidates: list[tuple[object, Listing]] = []
    opened: list[object] = []
    for name, cfg in config.sources().items():
        if only and name not in only:
            continue
        if not cfg.get("enabled") or name not in REGISTRY:
            continue
        until = _blocked_until(name)
        if until:
            msg = f"{name}: skipped - it asked us to slow down; trying again after {until}"
            summary["sources"][name] = {"skipped": msg}
            summary["errors"].append(msg)
            print(f"[discover] {msg}", flush=True)
            continue
        src = REGISTRY[name](cfg)
        opened.append(src)
        print(f"[discover] {name}: searching...", flush=True)
        try:
            found = src.search(prefs)
            stats = {"found": len(found)}
            kept = 0
            for l in found:
                if not title_ok(l.title, s) or not location_ok(l.location, s.get("locations", [])) \
                        or config.normalize_company(l.company) in excluded or _too_old(l.posted, s.get("max_age_days", 0)):
                    summary["filtered_out"] += 1
                    continue
                keys = store.dedupe_keys(l.company, l.title, l.url, l.source, l.source_id)
                if any(k in seen for k in keys):
                    summary["duplicates"] += 1
                    continue
                candidates.append((src, l))
                for k in keys:  # also dedupes across sources within this run
                    seen[k] = "pending"
                kept += 1
            stats["kept"] = kept
            for e in getattr(src, "errors", []):
                summary["errors"].append(f"{name}: {e}")
            summary["sources"][name] = stats
            if not dry_run:
                store.event("source_done", source=name, **stats)
            print(f"[discover] {name}: {stats['found']} found, {kept} match your filters", flush=True)
        except Exception as e:
            summary["sources"][name] = {"error": str(e)}
            summary["errors"].append(f"{name}: {e}")
            if not dry_run:
                store.event("source_error", source=name, error=str(e), trace=traceback.format_exc()[-1500:])
            print(f"[discover] {name}: FAILED - {e}", flush=True)

    # newest first, round-robin across sources so one source can't take every slot
    by_src: dict[str, list] = {}
    for src, l in candidates:
        by_src.setdefault(l.source, []).append((src, l))
    ordered = []
    while any(by_src.values()):
        for k in list(by_src):
            if by_src[k]:
                ordered.append(by_src[k].pop(0))

    seen = {k: v for k, v in seen.items() if v != "pending"}
    for src, l in ordered:
        if len(summary["created"]) >= limit:
            break
        if dry_run:
            summary["created"].append(f"{l.company} | {l.title} | {l.location} | {l.source}")
            continue
        if getattr(src, "blocked", False):  # don't keep knocking; not saved, so it's found again next time
            summary.setdefault("blocked_jds", {}).setdefault(l.source, 0)
            summary["blocked_jds"][l.source] += 1
            continue
        try:
            jd = src.fetch_jd(l)
            if len(jd) < 300:
                raise RuntimeError("job description too short / unreadable")
        except Blocked:
            summary.setdefault("blocked_jds", {}).setdefault(l.source, 0)
            summary["blocked_jds"][l.source] += 1
            continue
        except Exception as e:
            summary["errors"].append(f"JD fetch failed ({l.source}) {l.company} - {l.title}: {e}")
            store.event("jd_error", source=l.source, url=l.url, error=str(e))
            continue
        job_id = store.make_job_id(l.company, l.title, l.url)
        d = store.job_dir(job_id)
        d.mkdir(parents=True, exist_ok=True)
        (d / "jd.md").write_text(jd, encoding="utf-8")
        state = {"id": job_id, "queued_at": time.time(), "title": l.title, "company": l.company, "location": l.location, "url": l.url,
                 "apply_url": l.apply_url or l.url, "source": l.source, "source_id": l.source_id, "posted": l.posted,
                 "source_extra": l.extra, "discovered_at": store.now(), "run_id": (store.current_run() or {}).get("id"),
                 "flag": None, "fit": None, "decision": None, "attempts": {}, "notes": "", "next_action": "",
                 "next_action_date": ""}
        store.set_stage(state, store.NEW, f"found on {l.source}")
        for k in store.dedupe_keys(l.company, l.title, l.url, l.source, l.source_id):
            seen[k] = job_id
        summary["created"].append(job_id)
        print(f"[discover] saved {l.company} - {l.title}", flush=True)

    for src in opened:  # close browser-based sources
        if hasattr(src, "close"):
            src.close()
        if getattr(src, "blocked", False):
            after = _set_blocked(src.name, int(src.cfg.get("cooldown_minutes", 120)))
            n = (summary.get("blocked_jds") or {}).get(src.name, 0)
            summary["errors"].append(f"{src.name}: asked us to slow down - pausing it until {after}"
                                     + (f"; {n} job(s) it found will be picked up then" if n else ""))

    if not dry_run:
        store.save_seen(seen)
    if dry_run:  # a preview must not touch the run record or the log
        return summary
    store.event("discovery_done", created=len(summary["created"]), filtered_out=summary["filtered_out"],
                duplicates=summary["duplicates"], errors=len(summary["errors"]))
    store.update_run(phase="discovered", discovery=summary)
    return summary

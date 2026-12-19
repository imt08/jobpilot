"""Job folders, per-job state machine, run records and structured logging.

Each job lives in workspace/jobs/<job_id>/ with:
  state.json          machine-readable state (stage, flag, decision, history...)
  jd.md               the job description as scraped (agents read this, not the live URL)
  fit.json            step 1 (agent): JD details + fit score, no web research
  company.json        step 2 (agent, or filled by code from the company index): company facts, flag, founders
  tailor.json         step 3 (agent): which base resume was tailored
  analysis.json       code merges the three above - the review page reads this
  summary.md          human-readable summary, rendered from analysis.json by code
  resume.*            tailored resume (docx edits applied by code / tex edited by agent)
  changes.md          every resume change + the knowledge-base fact it came from
  cover_letter.md/.pdf
  outreach_email.md   (startups only) draft email to a founder
  log.md              human-readable history of this job
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import paths

# ---- stages -------------------------------------------------------------------------------
NEW = "new"                      # discovered, JD saved; waiting for the fit check
SCREENED = "screened"            # fit check passed; waiting for company research
ANALYZED = "analyzed"            # company known; waiting for tailoring
READY = "ready_for_review"       # resume + cover letter rendered; waiting for the user
LOW_FIT = "low_fit"              # closed by the fit check; nothing more to do
NEEDS_ATTENTION = "needs_attention"  # an automated step failed repeatedly
# user decisions / apply lifecycle
APPROVED = "approved"            # user approved: Claude may submit it
SELF_APPLY = "self_apply"        # user will apply themselves
DISMISSED = "dismissed"
APPLYING = "applying"
APPLIED = "applied"
NEEDS_YOU = "needs_you"          # auto-apply hit something only a human can do
# outcomes
INTERVIEW = "interview"
OFFER = "offer"
REJECTED = "rejected"

AGENT_STAGES = (NEW, SCREENED, ANALYZED)
MAX_ATTEMPTS = 2
ALL_STAGES = [NEW, SCREENED, ANALYZED, READY, LOW_FIT, NEEDS_ATTENTION, APPROVED, SELF_APPLY, DISMISSED,
              APPLYING, APPLIED, NEEDS_YOU, INTERVIEW, OFFER, REJECTED]


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def slug(text: str, n: int = 40) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return s[:n].strip("-") or "x"


def make_job_id(company: str, title: str, url: str) -> str:
    h = hashlib.sha1((url or f"{company}|{title}").encode()).hexdigest()[:6]
    return f"{slug(company, 24)}--{slug(title, 32)}--{h}"


# ---- job state -----------------------------------------------------------------------------
def job_dir(job_id: str) -> Path:
    return paths.JOBS / job_id


def load(job_id: str) -> dict:
    p = job_dir(job_id) / "state.json"
    if not p.exists():
        raise SystemExit(f"Unknown job id: {job_id}")
    return json.loads(p.read_text(encoding="utf-8"))


def save(state: dict) -> None:
    d = job_dir(state["id"])
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / "state.json.tmp"
    tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(d / "state.json")


def all_jobs() -> list[dict]:
    out = []
    if not paths.JOBS.exists():
        return out
    for d in sorted(paths.JOBS.iterdir()):
        f = d / "state.json"
        if f.exists():
            try:
                out.append(json.loads(f.read_text(encoding="utf-8")))
            except json.JSONDecodeError:
                pass
    return out


def set_stage(state: dict, stage: str, note: str = "", **fields: Any) -> dict:
    state["stage"] = stage
    state["updated_at"] = now()
    state.update(fields)
    state.setdefault("history", []).append({"stage": stage, "at": state["updated_at"], "note": note})
    save(state)
    job_log(state["id"], f"→ **{stage}** {note}".rstrip())
    event("stage", job=state["id"], stage=stage, note=note)
    return state


def job_log(job_id: str, line: str) -> None:
    p = job_dir(job_id) / "log.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8") as f:
        f.write(f"- `{now()}` {line}\n")


# ---- runs + structured log -------------------------------------------------------------------
def current_run() -> dict | None:
    p = paths.RUNS / "current.json"
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return None


def save_run(run: dict) -> None:
    paths.RUNS.mkdir(parents=True, exist_ok=True)
    (paths.RUNS / f"{run['id']}.json").write_text(json.dumps(run, indent=2), encoding="utf-8")
    (paths.RUNS / "current.json").write_text(json.dumps(run, indent=2), encoding="utf-8")


def start_run(target: int | None = None, check_limit: int | None = None) -> dict:
    """target = good jobs (passing the fit check) to find; check_limit = most jobs to fit-check."""
    rid = datetime.now().strftime("%Y%m%d-%H%M%S")
    n = 1
    while (paths.RUNS / f"{rid}{'' if n == 1 else f'-{n}'}.json").exists():  # two runs in the same second
        n += 1
    rid = rid if n == 1 else f"{rid}-{n}"
    run = {"id": rid, "started_at": now(), "started_epoch": time.time(),
           "phase": "starting", "finished_at": None, "notes": [], "target": target, "check_limit": check_limit}
    save_run(run)
    event("run_start", run=run["id"])
    return run


def update_run(**fields: Any) -> dict | None:
    run = current_run()
    if not run:
        return None
    run.update(fields)
    save_run(run)
    return run


def event(kind: str, **data: Any) -> None:
    """Append one structured event to the current run's JSONL log (or misc.jsonl outside a run)."""
    paths.LOGS.mkdir(parents=True, exist_ok=True)
    run = current_run()
    name = f"run-{run['id']}.jsonl" if run and not run.get("finished_at") else "misc.jsonl"
    rec = {"at": now(), "kind": kind, **data}
    with open(paths.LOGS / name, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


# ---- dedupe index ---------------------------------------------------------------------------
def _seen_path() -> Path:
    return paths.WORKSPACE / "seen.json"


def load_seen() -> dict:
    p = _seen_path()
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def save_seen(seen: dict) -> None:
    _seen_path().write_text(json.dumps(seen, indent=1), encoding="utf-8")


def dedupe_keys(company: str, title: str, url: str, source: str, source_id: str) -> list[str]:
    from .config import normalize_company
    keys = [f"ct:{normalize_company(company)}|{slug(title, 80)}"]
    if source_id:
        keys.append(f"id:{source}:{source_id}")
    if url:
        keys.append(f"url:{url.split('?')[0].rstrip('/')}")
    return keys

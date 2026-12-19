"""Usage measurement + estimates, read from Claude Code's own session logs.

Claude Code writes every request (with token counts) to ~/.claude/projects/<project>/*.jsonl,
and subagents to <session>/subagents/agent-*.jsonl (+ .meta.json with the task description).
We sum those - nothing is guessed once a run has happened.

On a Pro/Max plan you are not billed per token; "API-equivalent $" is just a yardstick.
Check your remaining plan allowance with /usage in Claude Code.
"""
from __future__ import annotations

import json
import math
import re
from datetime import datetime
from pathlib import Path

from . import config, paths, store


def project_log_dir() -> Path:
    name = re.sub(r"[^A-Za-z0-9]", "-", str(paths.ROOT))
    return Path.home() / ".claude" / "projects" / name


def _price(model: str) -> dict:
    m = config.pricing().get("models", {})
    for k, v in m.items():
        if k != "default" and model and model.startswith(k):
            return v
    return m.get("default", {"input": 4, "output": 20, "cache_read": 0.2})


def cost(u: dict, model: str) -> float:
    p = _price(model)
    cc = u.get("cache_creation") or {}
    w1h = cc.get("ephemeral_1h_input_tokens", 0)
    w5m = cc.get("ephemeral_5m_input_tokens", u.get("cache_creation_input_tokens", 0) - w1h)
    return (u.get("input_tokens", 0) * p["input"] + u.get("output_tokens", 0) * p["output"]
            + u.get("cache_read_input_tokens", 0) * p["cache_read"]
            + w5m * p["input"] * 1.25 + w1h * p["input"] * 2) / 1e6


STEP_LABEL = {"fit": "Fit check", "company": "Company research", "tailor": "Resume + letter"}


def _epoch(ts: str) -> float | None:
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()
    except (AttributeError, ValueError):
        return None


def _step_bounds(state: dict) -> tuple[float, float]:
    """When a job left the fit step and the company step (from its stage history).
    A job closed by the fit check stays in "fit" to the end, including the agent's closing message."""
    inf = float("inf")
    fit_end = comp_end = inf
    for h in state.get("history", []):
        t = _epoch(h.get("at", "")) or inf
        if h["stage"] in (store.SCREENED, store.ANALYZED) and fit_end == inf:
            fit_end = t
        if h["stage"] == store.ANALYZED and comp_end == inf:
            comp_end = t
    return fit_end, comp_end


def _step_at(ts: float | None, bounds: tuple[float, float]) -> str:
    if ts is None or ts < bounds[0]:
        return "fit"
    return "company" if ts < bounds[1] else "tailor"


def _iter_file(f: Path, since: float | None):
    seen = set()
    for line in f.open(encoding="utf-8", errors="replace"):
        try:
            o = json.loads(line)
        except json.JSONDecodeError:
            continue
        if o.get("type") != "assistant":
            continue
        msg = o.get("message") or {}
        u = msg.get("usage")
        rid = o.get("requestId") or msg.get("id")
        if not u or rid in seen:
            continue
        seen.add(rid)
        ts = _epoch(o.get("timestamp", ""))
        if since and ts is not None and ts < since:
            continue
        yield msg.get("model", ""), u, ts


def _blank():
    return {"requests": 0, "input": 0, "output": 0, "cache_read": 0, "cache_write": 0, "usd": 0.0}


def _add(acc: dict, model: str, u: dict):
    acc["requests"] += 1
    acc["input"] += u.get("input_tokens", 0)
    acc["output"] += u.get("output_tokens", 0)
    acc["cache_read"] += u.get("cache_read_input_tokens", 0)
    acc["cache_write"] += u.get("cache_creation_input_tokens", 0)
    acc["usd"] += cost(u, model)


def measure(since: float | None = None) -> dict:
    """Totals since a time: coordinator (main chat) vs job agents (per job id when identifiable)."""
    root = project_log_dir()
    res = {"coordinator": _blank(), "agents": _blank(), "per_job": {}, "other_agents": _blank(), "log_dir": str(root),
           "per_step": {k: {**_blank(), "jobs": 0} for k in STEP_LABEL}}
    if not root.exists():
        return res
    for f in root.glob("*.jsonl"):
        for model, u, _ in _iter_file(f, since):
            _add(res["coordinator"], model, u)
    states = {s["id"]: s for s in store.all_jobs()}
    job_ids = set(states)
    step_jobs: dict[str, set] = {k: set() for k in STEP_LABEL}
    for f in root.glob("*/subagents/agent-*.jsonl"):
        meta = f.with_suffix(".meta.json")
        desc = ""
        if meta.exists():
            try:
                desc = json.dumps(json.loads(meta.read_text(encoding="utf-8")))
            except json.JSONDecodeError:
                pass
        if not desc:
            desc = f.open(encoding="utf-8", errors="replace").read(4000)
        jid = next((j for j in job_ids if j in desc), None)
        bounds = _step_bounds(states[jid]) if jid else None
        for model, u, ts in _iter_file(f, since):
            if jid:
                _add(res["agents"], model, u)
                _add(res["per_job"].setdefault(jid, _blank()), model, u)
                step = _step_at(ts, bounds)
                _add(res["per_step"][step], model, u)
                step_jobs[step].add(jid)
            else:
                _add(res["other_agents"], model, u)
    for k, js in step_jobs.items():
        res["per_step"][k]["jobs"] = len(js)
    return res


def _history_file() -> Path:
    return paths.WORKSPACE / "usage_history.json"


def record_run(run: dict, checked: int | None = None, passed: int | None = None) -> dict:
    m = measure(since=run.get("started_epoch"))
    jobs = len(m["per_job"])
    entry = {"run": run["id"], "jobs": jobs, "coordinator": m["coordinator"], "agents": m["agents"], "per_step": m["per_step"],
             "checked": checked, "passed": passed,
             "per_job_avg": ({k: v / jobs for k, v in m["agents"].items()} if jobs else None)}
    hist = json.loads(_history_file().read_text()) if _history_file().exists() else []
    hist = [h for h in hist if h["run"] != run["id"]] + [entry]
    _history_file().write_text(json.dumps(hist, indent=1))
    return entry


def _per_job(hist: list[dict], step: str) -> float | None:
    usd = sum(h["per_step"][step]["usd"] for h in hist if h.get("per_step"))
    n = sum(h["per_step"][step]["jobs"] for h in hist if h.get("per_step"))
    return usd / n if n else None


def pass_rate() -> float:
    """Share of checked jobs that passed the fit check in your recent runs (or the starting assumption)."""
    hist = json.loads(_history_file().read_text()) if _history_file().exists() else []
    recent = [h for h in hist if h.get("checked")][-5:]
    checked = sum(h["checked"] for h in recent)
    passed = sum(h.get("passed") or 0 for h in recent)
    return passed / checked if checked and passed else config.pricing().get("defaults", {}).get("steps", {}).get("pass_rate", 0.3)


def estimate(target: int) -> dict:
    """Projected usage for a run looking for `target` good jobs: every checked job costs a fit check, every
    good job also costs company research + resume + letter. From your real history when there is some."""
    hist = json.loads(_history_file().read_text()) if _history_file().exists() else []
    recent = [h for h in hist if h.get("jobs")][-5:]
    d = config.pricing().get("defaults", {})
    st = d.get("steps", {})
    fit = _per_job(recent, "fit") or st.get("fit_usd", 0.05)
    good = (_per_job(recent, "company") or st.get("company_usd", 0.04)) + (_per_job(recent, "tailor") or st.get("tailor_usd", 0.06))
    checked = sum(h.get("checked") or 0 for h in recent)
    passed = sum(h.get("passed") or 0 for h in recent)
    rate = pass_rate()
    if recent:
        overhead = sum(h["coordinator"]["usd"] for h in recent) / len(recent)
        basis = f"your last {len(recent)} run(s)" + (f" ({passed} of {checked} checked jobs passed)" if checked else "")
    else:
        pr = d["per_run"]
        overhead = cost({"input_tokens": pr["input"], "output_tokens": pr["output"], "cache_read_input_tokens": pr["cache_read"],
                         "cache_creation_input_tokens": pr["cache_write"],
                         "cache_creation": {"ephemeral_1h_input_tokens": pr["cache_write"]}}, pr["model"])
        basis = "starting assumptions (no finished runs yet)"
    cap = config.check_limit(target)
    checks = min(cap, math.ceil(target / max(rate, 0.01)))
    return {"jobs": target, "basis": basis, "pass_rate_pct": round(rate * 100), "expected_checks": checks,
            "check_limit": cap, "fit_usd": round(fit, 3), "good_job_usd": round(good, 3),
            "run_overhead_usd": round(overhead, 2),
            "total_usd": round(overhead + checks * fit + target * good, 2),
            "max_usd": round(overhead + cap * fit + target * good, 2)}


def fmt_tokens(n: float) -> str:
    return f"{n / 1e6:.2f}M" if n >= 1e6 else f"{n / 1e3:.0f}k"


def report(since: float | None = None) -> str:
    m = measure(since)
    tot = lambda a: a["input"] + a["output"] + a["cache_read"] + a["cache_write"]
    lines = [f"Coordinator (your chat): {fmt_tokens(tot(m['coordinator']))} tokens, ~${m['coordinator']['usd']:.2f} API-equivalent",
             f"Job agents: {fmt_tokens(tot(m['agents']))} tokens, ~${m['agents']['usd']:.2f} across {len(m['per_job'])} job(s)"]
    if m["per_job"]:
        avg = m["agents"]["usd"] / len(m["per_job"])
        lines.append(f"Average per job: ~${avg:.2f} ({fmt_tokens(tot(m['agents']) / len(m['per_job']))} tokens, mostly cheap cache reads)")
        for k, v in m["per_step"].items():
            if v["requests"]:
                lines.append(f"  {STEP_LABEL[k]}: ~${v['usd']:.2f} for {v['jobs']} job(s) (~${v['usd'] / v['jobs']:.2f}/job)")
    if m["other_agents"]["requests"]:
        lines.append(f"Other subagents: ~${m['other_agents']['usd']:.2f}")
    lines.append("On a Pro/Max plan this is not billed per token - check what's left with /usage.")
    return "\n".join(lines)

"""Usage measurement + estimates, read from Claude Code's own session logs.

Claude Code writes every request (with token counts) to ~/.claude/projects/<project>/*.jsonl,
and subagents to <session>/subagents/agent-*.jsonl (+ .meta.json with the task description).
We sum those - nothing is guessed once a run has happened.

On a Pro/Max plan you are not billed per token; "API-equivalent $" is just a yardstick.
Check your remaining plan allowance with /usage in Claude Code.
"""
from __future__ import annotations

import json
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
        if since:
            try:
                ts = datetime.fromisoformat(o["timestamp"].replace("Z", "+00:00")).timestamp()
                if ts < since:
                    continue
            except (KeyError, ValueError):
                pass
        yield msg.get("model", ""), u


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
    res = {"coordinator": _blank(), "agents": _blank(), "per_job": {}, "other_agents": _blank(), "log_dir": str(root)}
    if not root.exists():
        return res
    for f in root.glob("*.jsonl"):
        for model, u in _iter_file(f, since):
            _add(res["coordinator"], model, u)
    job_ids = {s["id"] for s in store.all_jobs()}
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
        for model, u in _iter_file(f, since):
            if jid:
                _add(res["agents"], model, u)
                _add(res["per_job"].setdefault(jid, _blank()), model, u)
            else:
                _add(res["other_agents"], model, u)
    return res


def _history_file() -> Path:
    return paths.WORKSPACE / "usage_history.json"


def record_run(run: dict) -> dict:
    m = measure(since=run.get("started_epoch"))
    jobs = len(m["per_job"])
    entry = {"run": run["id"], "jobs": jobs, "coordinator": m["coordinator"], "agents": m["agents"],
             "per_job_avg": ({k: v / jobs for k, v in m["agents"].items()} if jobs else None)}
    hist = json.loads(_history_file().read_text()) if _history_file().exists() else []
    hist = [h for h in hist if h["run"] != run["id"]] + [entry]
    _history_file().write_text(json.dumps(hist, indent=1))
    return entry


def estimate(n_jobs: int) -> dict:
    """Projected usage for a run processing n_jobs, from your real history if available."""
    hist = json.loads(_history_file().read_text()) if _history_file().exists() else []
    hist = [h for h in hist if h.get("jobs")]
    d = config.pricing().get("defaults", {})
    if hist:
        recent = hist[-5:]
        jobs = sum(h["jobs"] for h in recent)
        per_job_usd = sum(h["agents"]["usd"] for h in recent) / jobs
        per_job_tok = sum(h["agents"]["input"] + h["agents"]["output"] + h["agents"]["cache_read"] + h["agents"]["cache_write"]
                          for h in recent) / jobs
        per_run_usd = sum(h["coordinator"]["usd"] for h in recent) / len(recent)
        basis = f"average of your last {len(recent)} run(s) ({jobs} jobs)"
    else:
        pj, pr = d["per_job"], d["per_run"]
        u = lambda x: {"input_tokens": x["input"], "output_tokens": x["output"], "cache_read_input_tokens": x["cache_read"],
                       "cache_creation_input_tokens": x["cache_write"], "cache_creation": {"ephemeral_1h_input_tokens": x["cache_write"]}}
        per_job_usd = cost(u(pj), pj["model"])
        per_job_tok = pj["input"] + pj["output"] + pj["cache_read"] + pj["cache_write"]
        per_run_usd = cost(u(pr), pr["model"])
        basis = "starting assumptions (no finished runs yet)"
    return {"jobs": n_jobs, "basis": basis, "per_job_usd": round(per_job_usd, 3),
            "per_job_tokens": int(per_job_tok), "run_overhead_usd": round(per_run_usd, 3),
            "total_usd": round(per_run_usd + n_jobs * per_job_usd, 2)}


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
    if m["other_agents"]["requests"]:
        lines.append(f"Other subagents: ~${m['other_agents']['usd']:.2f}")
    lines.append("On a Pro/Max plan this is not billed per token - check what's left with /usage.")
    return "\n".join(lines)

"""Company index: facts about companies, saved so the web research happens once per company, not once per job.

Two layers, one JSON file per company (named by the normalized company name):
  config/company_index/   shared - curated by the maintainer and shipped with each release
  workspace/companies/    local  - written by this user's runs; never overwritten by an update
A lookup takes the more recently checked of the two. Entries hold public company facts only - never
anything about the user.
"""
from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path

from . import config, paths, store

FIELDS = ("name", "website", "what_they_do", "employees", "stage", "funding", "founded", "hq", "sources",
          "flag", "flag_reason", "founders", "founders_note", "checked_at")


def key(name: str) -> str:
    return store.slug(config.normalize_company(name), 60)


def _read(p: Path) -> dict | None:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _age_days(e: dict) -> int | None:
    try:
        return (date.today() - datetime.fromisoformat(str(e.get("checked_at"))[:10]).date()).days
    except ValueError:
        return None


def lookup(name: str) -> dict | None:
    """Best known entry for a company, with `_where` (shared/local) and `_age_days` added; None if unknown."""
    k = key(name)
    found = []
    for where, root in (("shared", paths.COMPANY_INDEX_SHARED), ("local", paths.COMPANY_INDEX_LOCAL)):
        e = _read(root / f"{k}.json")
        if e:
            found.append({**e, "_where": where, "_age_days": _age_days(e)})
    if not found:
        return None
    return max(found, key=lambda e: str(e.get("checked_at") or ""))


def is_fresh(e: dict | None) -> bool:
    if not e or e.get("_age_days") is None:
        return False
    return e["_age_days"] <= config.preferences()["limits"]["company_info_max_age_days"]


def is_complete(e: dict | None) -> bool:
    """Enough to skip the research step entirely."""
    if not e or not (e.get("what_they_do") or "").strip() or e.get("flag") not in ("AUTO", "BIG_CO", "STARTUP"):
        return False
    if e["flag"] == "STARTUP" and not e.get("founders") and not (e.get("founders_note") or "").strip():
        return False
    return True


def save_local(listed_name: str, company: dict, flag: str, flag_reason: str, founders: list,
               founders_note: str = "") -> Path:
    """Saved under the name the job site uses (that's what lookups use); `name` keeps the researched name."""
    e = {**{k: company.get(k) for k in FIELDS if k in company}, "name": company.get("name") or listed_name, "flag": flag, "flag_reason": flag_reason,
         "founders": founders or [], "founders_note": founders_note or "", "checked_at": date.today().isoformat()}
    paths.COMPANY_INDEX_LOCAL.mkdir(parents=True, exist_ok=True)
    p = paths.COMPANY_INDEX_LOCAL / f"{key(listed_name)}.json"
    p.write_text(json.dumps(e, indent=1, ensure_ascii=False), encoding="utf-8")
    return p


def all_entries() -> list[dict]:
    out = {}
    for where, root in (("shared", paths.COMPANY_INDEX_SHARED), ("local", paths.COMPANY_INDEX_LOCAL)):
        for f in sorted(root.glob("*.json")) if root.exists() else []:
            e = _read(f)
            if e:
                e = {**e, "_where": where, "_age_days": _age_days(e)}
                if f.stem not in out or str(e.get("checked_at") or "") > str(out[f.stem].get("checked_at") or ""):
                    out[f.stem] = e
    return list(out.values())


def share(keys: list[str] | None) -> list[str]:
    """Maintainer tool: copy local entries into the shared index (to ship in the next release)."""
    paths.COMPANY_INDEX_SHARED.mkdir(parents=True, exist_ok=True)
    done = []
    for f in sorted(paths.COMPANY_INDEX_LOCAL.glob("*.json")) if paths.COMPANY_INDEX_LOCAL.exists() else []:
        if keys and f.stem not in keys:
            continue
        e = _read(f)
        if not e:
            continue
        dst = paths.COMPANY_INDEX_SHARED / f.name
        old = _read(dst)
        if old and str(old.get("checked_at") or "") >= str(e.get("checked_at") or ""):
            continue
        dst.write_text(json.dumps({k: e[k] for k in FIELDS if k in e}, indent=1, ensure_ascii=False), encoding="utf-8")
        done.append(f.stem)
    return done


def backfill() -> list[str]:
    """Fill the local index from jobs analyzed before the index existed."""
    added = []
    for s in store.all_jobs():
        a = _read(store.job_dir(s["id"]) / "analysis.json") or {}
        c, flag = a.get("company") or {}, a.get("flag")
        if not c.get("what_they_do") or flag not in ("AUTO", "BIG_CO", "STARTUP"):
            continue
        if (paths.COMPANY_INDEX_LOCAL / f"{key(s['company'])}.json").exists():
            continue
        p = save_local(s["company"], c, flag, a.get("flag_reason", ""), a.get("founders") or [], a.get("founders_note", ""))
        when = (s.get("discovered_at") or "")[:10]
        if when:  # date it by when it was actually researched
            e = _read(p)
            e["checked_at"] = when
            p.write_text(json.dumps(e, indent=1, ensure_ascii=False), encoding="utf-8")
        added.append(s["company"])
    return added

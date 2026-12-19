"""Loading user preferences and source/company configuration."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from . import paths


def load_yaml(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return default if data is None else data


def save_yaml(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, sort_keys=False, allow_unicode=True)


DEFAULT_PREFS: dict = {
    "search": {
        "keywords": [],              # the search plan is written per person by /job-setup - no field assumed
        "locations": [],
        "experience_years": None,
        "include_title_words": [],   # empty = every title passes
        "exclude_title_words": [],
        "exclude_companies": [],
        "max_age_days": 14,
    },
    "limits": {
        "max_checks_per_good_job": 5,
        "max_parallel_agents": 5,
        "min_fit_score": 60,
        "close_on_seniority_mismatch": True,
        "company_info_max_age_days": 90,
    },
    "flags": {
        "big_company_min_employees": 1000,
        "startup_max_employees": 100,
        "startup_stages": ["pre-seed", "seed", "series a"],
    },
}


def _merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def preferences() -> dict:
    return _merge(DEFAULT_PREFS, load_yaml(paths.PROFILE / "preferences.yaml", {}))


DEFAULT_GOOD_JOBS = 5


def good_jobs_target(prefs: dict | None = None) -> int:
    """How many good jobs (passing the fit check) /job-find aims for when no number is given.
    `max_new_jobs_per_run` is the old name of this setting."""
    lim = (prefs or preferences())["limits"]
    return int(lim.get("good_jobs_per_run") or lim.get("max_new_jobs_per_run") or DEFAULT_GOOD_JOBS)


def check_limit(target: int, prefs: dict | None = None) -> int:
    """Most jobs one run may fit-check while looking for `target` good ones."""
    return target * int((prefs or preferences())["limits"]["max_checks_per_good_job"])


def sources() -> dict:
    """User's source selection (profile/sources.yaml) layered over shipped defaults."""
    default = load_yaml(paths.CONFIG / "sources.yaml", {})
    user = load_yaml(paths.PROFILE / "sources.yaml", {})
    merged = {}
    for name, cfg in default.items():
        merged[name] = _merge(cfg, user.get(name, {}))
    for name, cfg in user.items():
        merged.setdefault(name, cfg)
    return merged


def companies() -> list[dict]:
    """Company career boards (Greenhouse/Lever/Ashby). Shipped list + user's additions."""
    base = load_yaml(paths.CONFIG / "companies.yaml", []) or []
    extra = load_yaml(paths.PROFILE / "companies.yaml", []) or []
    seen, out = set(), []
    for c in base + extra:
        key = (c.get("ats"), c.get("token"))
        if key not in seen:
            seen.add(key)
            out.append(c)
    return out


def big_companies() -> set[str]:
    base = load_yaml(paths.CONFIG / "big_companies.yaml", []) or []
    extra = (preferences().get("flags") or {}).get("big_companies_extra", []) or []
    return {normalize_company(n) for n in base + extra}


def normalize_company(name: str) -> str:
    n = (name or "").lower()
    for junk in (" private limited", " pvt. ltd.", " pvt ltd", " pvt. ltd", " limited", " ltd.", " ltd",
                 " technologies", " technology", " inc.", " inc", " llp", " india", ","):
        n = n.replace(junk, "")
    return " ".join(n.split())


def pricing() -> dict:
    return load_yaml(paths.CONFIG / "pricing.yaml", {})

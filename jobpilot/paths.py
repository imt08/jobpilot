"""Well-known locations. Everything personal lives in profile/ and workspace/ (both git-ignored)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config"
TEMPLATES = ROOT / "templates"
EXAMPLES = ROOT / "examples"
COMPANY_INDEX_SHARED = CONFIG / "company_index"   # curated, shipped with releases

PROFILE = ROOT / "profile"
RESUMES = PROFILE / "resumes"
KB = PROFILE / "knowledge_base"

WORKSPACE = ROOT / "workspace"
JOBS = WORKSPACE / "jobs"
LOGS = WORKSPACE / "logs"
RUNS = WORKSPACE / "runs"
COMPANY_INDEX_LOCAL = WORKSPACE / "companies"     # what this user's runs found
CACHE = WORKSPACE / ".cache"
BROWSER_PROFILE = WORKSPACE / ".browser"


def ensure_dirs() -> None:
    for p in (PROFILE, RESUMES, KB, WORKSPACE, JOBS, LOGS, RUNS, CACHE, COMPANY_INDEX_LOCAL):
        p.mkdir(parents=True, exist_ok=True)

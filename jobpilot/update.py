"""Updating JobPilot to the latest release, without touching the user's data.

Releases are git tags (v0.2.0, ...) with a GitHub release whose notes are shown to the user. An update
downloads that release's source zip, backs up the files it will replace, and copies the new program files in.
These are never touched: profile/, workspace/ (except our own cache), .venv/, .tools/, .git/ and local
Claude Code settings. Files that the previous release installed and the new one no longer has are removed.
Only the public GitHub API is used; nothing about the user is sent.
"""
from __future__ import annotations

import io
import json
import re
import shutil
import time
import zipfile
from pathlib import Path

import requests

from . import config, paths

KEEP = ("profile/", "workspace/", ".venv/", ".tools/", ".git/", ".claude/settings.local.json")
UA = {"User-Agent": "jobpilot-updater", "Accept": "application/vnd.github+json"}
MANIFEST = paths.CACHE / "installed_files.json"
CHECK_CACHE = paths.CACHE / "update_check.json"
ADDED = "_added_by_update.json"   # inside a backup: files the update created (removed again on rollback)


def repo() -> str:
    url = (config.load_yaml(paths.CONFIG / "project.yaml", {}) or {}).get("repo_url", "")
    m = re.search(r"github\.com/([^/]+/[^/]+?)(?:\.git)?/?$", url)
    if not m:
        raise SystemExit(f"config/project.yaml has no GitHub repo_url (found {url!r})")
    return m.group(1)


def current_version() -> str:
    m = re.search(r'^version\s*=\s*"([^"]+)"', (paths.ROOT / "pyproject.toml").read_text(encoding="utf-8"), re.M)
    return m.group(1) if m else "0"


def _v(s: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", s)[:3]) or (0,)


def latest(timeout: float = 15) -> dict:
    """The newest release: {tag, version, notes, zip}. Raises RuntimeError with a plain-language reason."""
    try:
        r = requests.get(f"https://api.github.com/repos/{repo()}/releases/latest", headers=UA, timeout=timeout)
    except requests.RequestException as e:
        raise RuntimeError(f"couldn't reach GitHub ({e.__class__.__name__}) - check the internet connection")
    if r.status_code == 404:
        raise RuntimeError("no release found - the repo may be private, or no version has been released yet")
    if r.status_code != 200:
        raise RuntimeError(f"GitHub answered {r.status_code} - try again later")
    j = r.json()
    return {"tag": j["tag_name"], "version": j["tag_name"].lstrip("v"), "notes": (j.get("body") or "").strip(),
            "zip": j["zipball_url"]}


def check(cached: bool = False) -> dict:
    """{current, latest, newer, notes} or {current, error}. cached=True reuses a result from the last 24h."""
    cur = current_version()
    if cached and CHECK_CACHE.exists():
        try:
            c = json.loads(CHECK_CACHE.read_text(encoding="utf-8"))
            if time.time() - c.get("at", 0) < 86400 and c.get("current") == cur:
                return c
        except json.JSONDecodeError:
            pass
    try:
        rel = latest(timeout=5 if cached else 15)
        res = {"current": cur, "latest": rel["version"], "tag": rel["tag"], "newer": _v(rel["version"]) > _v(cur),
               "notes": rel["notes"], "at": time.time()}
    except RuntimeError as e:
        return {"current": cur, "error": str(e)}
    paths.CACHE.mkdir(parents=True, exist_ok=True)
    CHECK_CACHE.write_text(json.dumps(res), encoding="utf-8")
    return res


def _kept(rel: str) -> bool:
    return any(rel == k.rstrip("/") or rel.startswith(k) for k in KEEP)


def _installed_now() -> list[str]:
    if MANIFEST.exists():
        try:
            return json.loads(MANIFEST.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return []


def install(force: bool = False) -> dict:
    """Download and install the latest release. Returns {from, to, notes, changed, removed, backup}."""
    if (paths.ROOT / ".git").exists() and not force:
        raise SystemExit("This folder is a git checkout (a developer copy) - update it with git instead "
                         "(`git pull`), so local work isn't overwritten.")
    cur = current_version()
    rel = latest()
    if _v(rel["version"]) <= _v(cur) and not force:
        return {"from": cur, "to": cur, "up_to_date": True, "notes": ""}
    r = requests.get(rel["zip"], headers=UA, timeout=120)
    r.raise_for_status()
    z = zipfile.ZipFile(io.BytesIO(r.content))
    names = [n for n in z.namelist() if not n.endswith("/")]
    prefix = names[0].split("/", 1)[0] + "/"  # GitHub wraps everything in <owner>-<repo>-<sha>/
    files = {n[len(prefix):]: n for n in names if n.startswith(prefix)}
    files = {k: v for k, v in files.items() if k and not _kept(k)}
    if "pyproject.toml" not in files or "jobpilot/cli.py" not in files:
        raise SystemExit("the downloaded release doesn't look like JobPilot - nothing was changed")

    backup = paths.CACHE / f"backup-{cur}-{time.strftime('%Y%m%d-%H%M%S')}"
    old = set(_installed_now())
    removed = sorted(p for p in old - set(files) if not _kept(p) and (paths.ROOT / p).is_file())
    added = sorted(p for p in files if not (paths.ROOT / p).exists())
    backup.mkdir(parents=True, exist_ok=True)
    (backup / ADDED).write_text(json.dumps(added), encoding="utf-8")
    changed = []
    for relpath in sorted(set(files) | set(removed)):  # back up everything we'll overwrite or delete
        src = paths.ROOT / relpath
        if src.is_file():
            dst = backup / relpath
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
    for relpath, zname in files.items():
        dst = paths.ROOT / relpath
        data = z.read(zname)
        if not dst.exists() or dst.read_bytes() != data:
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(data)
            changed.append(relpath)
    for relpath in removed:
        (paths.ROOT / relpath).unlink()
    MANIFEST.write_text(json.dumps(sorted(files), indent=0), encoding="utf-8")
    CHECK_CACHE.unlink(missing_ok=True)
    return {"from": cur, "to": rel["version"], "notes": rel["notes"], "changed": changed, "removed": removed,
            "backup": str(backup.relative_to(paths.ROOT)).replace("\\", "/")}


def rollback() -> str:
    """Put back the files from the most recent backup (undo the last update)."""
    backups = sorted(paths.CACHE.glob("backup-*"), key=lambda p: p.stat().st_mtime)
    if not backups:
        raise SystemExit("no backup found - nothing to undo")
    b = backups[-1]
    try:
        added = json.loads((b / ADDED).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        added = []
    for relpath in added:
        if not _kept(relpath) and (paths.ROOT / relpath).is_file():
            (paths.ROOT / relpath).unlink()
    for f in b.rglob("*"):
        if f.is_file() and f.name != ADDED:
            dst = paths.ROOT / f.relative_to(b)
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, dst)
    MANIFEST.unlink(missing_ok=True)
    CHECK_CACHE.unlink(missing_ok=True)
    shutil.rmtree(b)  # so a second rollback doesn't re-apply the same backup
    return b.name

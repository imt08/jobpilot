"""Settings upgrades: bring a user's profile/ files up to date after JobPilot changes a setting's name or shape.

`doctor` runs `apply()` (at the start of every /job-find and after /jobpilot-update), so users never edit
anything by hand. Each migration runs once per profile (recorded in profile/.migrations.json), edits files
line by line so the user's own values and comments survive, and the file is backed up first.

To rename or reshape a setting: keep reading the old form in code for a while, and add a migration here.
Never delete or renumber an existing migration.
"""
from __future__ import annotations

import json
import re
import shutil
import time
from pathlib import Path

from . import paths

STATE = paths.PROFILE / ".migrations.json"


def _prefs() -> Path:
    return paths.PROFILE / "preferences.yaml"


def _rename_key(text: str, old: str, new: str, comment: str = "") -> str:
    """Rename a YAML key in place (keeps indentation and value). If the new key already exists, drop the old line."""
    if re.search(rf"^\s*{re.escape(new)}\s*:", text, re.M):
        return re.sub(rf"^\s*{re.escape(old)}\s*:.*\n?", "", text, flags=re.M)

    def sub(m):
        cmt = f"  # {comment}" if comment else (m.group(3) or "")
        return f"{m.group(1)}{new}: {m.group(2).strip()}{cmt}"
    return re.sub(rf"^(\s*){re.escape(old)}\s*:([^#\n]*)(\s*#.*)?$", sub, text, flags=re.M)


def _m001_good_jobs(text: str) -> str:
    return _rename_key(text, "max_new_jobs_per_run", "good_jobs_per_run",
                       "plain /job-find looks for this many good jobs (passing the fit check). `/job-find 6` overrides it once.")


# (id, what it does in plain words, file, function(text) -> new text)
MIGRATIONS = [
    ("001-good-jobs-per-run", "renamed max_new_jobs_per_run to good_jobs_per_run (it now means good jobs found)",
     _prefs, _m001_good_jobs),
]


def _applied() -> list[str]:
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []


def apply() -> list[str]:
    """Run pending migrations. Returns plain-language notes for the ones that changed something."""
    if not paths.PROFILE.exists():
        return []
    done, notes = _applied(), []
    backup = None
    for mid, desc, target, fn in MIGRATIONS:
        if mid in done:
            continue
        f = target()
        if f.exists():
            old = f.read_text(encoding="utf-8")
            new = fn(old)
            if new != old:
                if backup is None:
                    stamp, n = time.strftime('%Y%m%d-%H%M%S'), 1
                    while (paths.CACHE / f"profile-backup-{stamp}{'' if n == 1 else f'-{n}'}").exists():
                        n += 1
                    backup = paths.CACHE / f"profile-backup-{stamp}{'' if n == 1 else f'-{n}'}"
                dst = backup / f.relative_to(paths.PROFILE)
                if not dst.exists():
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(f, dst)
                f.write_text(new, encoding="utf-8")
                notes.append(f"{f.name}: {desc}")
        done.append(mid)  # also when there was nothing to change (e.g. a new profile)
    STATE.write_text(json.dumps(done, indent=1), encoding="utf-8")
    if backup:
        notes.append(f"backup of the old files: {str(backup.relative_to(paths.ROOT)).replace(chr(92), '/')}")
    return notes

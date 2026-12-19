"""Search-plan tweaks learned from results - suggested to the user, never applied automatically.

Looks at every job the fit check has judged: a title word that keeps showing up in closed jobs but never in
jobs that passed is a CANDIDATE exclude word (it would have saved those fit checks). Code only finds
candidates; Claude checks each against the knowledge base before suggesting it (a word can appear there as
"Java: none"), and the user decides.
"""
from __future__ import annotations

import re

from . import config, store

MIN_HITS = 3   # a word must appear in at least this many closed titles
GENERIC = {"and", "for", "the", "with", "of", "in", "at", "to", "a", "an", "i", "ii", "iii", "iv", "1", "2", "3",
           "sr", "jr", "remote", "india", "hybrid", "onsite", "team", "role", "position", "opening", "job"}


def _words(title: str) -> set[str]:
    return {w for w in re.findall(r"[a-z][a-z0-9+#.]*[a-z0-9+#]|[a-z]", (title or "").lower()) if w not in GENERIC}


def exclude_words() -> list[dict]:
    """[{word, closed, examples}] - title words worth adding to exclude_title_words."""
    s = config.preferences()["search"]
    have = {w.lower() for w in s.get("exclude_title_words", [])}
    protect = {w.lower() for w in s.get("include_title_words", [])} | {w for k in s.get("keywords", []) for w in _words(k)}
    passed_words: set[str] = set()
    closed: dict[str, list[str]] = {}
    for j in store.all_jobs():
        hist = {h["stage"] for h in j.get("history", [])}
        ws = _words(j.get("title", ""))
        if hist & {store.SCREENED, store.ANALYZED}:
            passed_words |= ws
        elif j["stage"] == store.LOW_FIT:
            for w in ws:
                closed.setdefault(w, []).append(f"{j['company']} - {j['title']}")
    queued = [j["title"] for j in store.all_jobs() if j["stage"] == store.NEW]
    out = []
    for w, titles in closed.items():
        if len(titles) < MIN_HITS or w in passed_words or w in have or w in protect:
            continue
        out.append({"word": w, "closed": len(titles), "examples": titles[:3],
                    "queued": sum(1 for t in queued if w in _words(t))})
    return sorted(out, key=lambda x: -x["closed"])


def seniority_note() -> str | None:
    """If the fit check keeps closing jobs for needing more experience, say so (LinkedIn's level filter or
    exclude words like 'senior' may help)."""
    import json
    n = 0
    for j in store.all_jobs():
        if j["stage"] != store.LOW_FIT:
            continue
        try:
            a = json.loads((store.job_dir(j["id"]) / "analysis.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if a.get("seniority") == "above":
            n += 1
    return f"{n} closed job(s) needed clearly more experience than you have" if n >= MIN_HITS else None

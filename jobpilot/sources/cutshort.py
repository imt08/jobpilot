"""Cutshort - public listing pages. Listings only carry title + link, so company/location
are read from each job page's schema.org JobPosting (capped by `max_details`)."""
from __future__ import annotations

import json
import re

from .base import Listing, Source, jobposting_from_html, jobposting_to_md
from ..store import slug


class Cutshort(Source):
    name = "cutshort"

    def __init__(self, cfg):
        super().__init__(cfg)
        self.errors: list[str] = []

    def search(self, prefs: dict) -> list[Listing]:
        s = prefs["search"]
        max_details = int(self.cfg.get("max_details", 20))
        urls: list[str] = []
        # Cutshort only has pages for known role/skill slugs (e.g. "backend-developer", "python"),
        # so try the keyword, then common rewrites. `slugs` in config overrides this.
        tried: list[str] = []
        for kw in s.get("keywords", []):
            for cand in (kw, kw.lower().replace("engineer", "developer")):
                if slug(cand, 60) not in tried:
                    tried.append(slug(cand, 60))
        for sl in self.cfg.get("slugs") or tried:
            page = self.get(f"https://cutshort.io/jobs/{sl}-jobs").text
            for m in re.finditer(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', page, re.S):
                try:
                    data = json.loads(m.group(1))
                except json.JSONDecodeError:
                    continue
                for item in (data.get("itemListElement") or []) if isinstance(data, dict) else []:
                    u = item.get("url")
                    if u and u not in urls:
                        urls.append(u)
        out: list[Listing] = []
        for u in urls[:max_details]:
            try:
                page = self.get(u).text
            except Exception:
                continue
            jp = jobposting_from_html(page)
            if not jp:
                continue
            org = jp.get("hiringOrganization") or {}
            loc = jp.get("jobLocation") or {}
            if isinstance(loc, list):
                loc = loc[0] if loc else {}
            out.append(Listing(
                source=self.name, source_id=u.rsplit("-", 1)[-1], title=jp.get("title", ""),
                company=org.get("name", "") if isinstance(org, dict) else str(org),
                location=((loc.get("address") or {}).get("addressLocality", "")) if isinstance(loc, dict) else "",
                url=u, posted=jp.get("datePosted", ""), description=jobposting_to_md(jp),
            ))
        return out

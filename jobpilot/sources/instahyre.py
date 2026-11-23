"""Instahyre - public job-search JSON API (no login)."""
from __future__ import annotations

from urllib.parse import urlencode

from .base import Listing, Source

API = "https://www.instahyre.com/api/v1/job_search?"


class Instahyre(Source):
    name = "instahyre"

    def search(self, prefs: dict) -> list[Listing]:
        s = prefs["search"]
        out: list[Listing] = []
        limit = int(self.cfg.get("per_query", 40))
        for kw in s.get("keywords", []):
            q = {"skills": kw, "job_type": 0, "limit": limit, "offset": 0}
            if s.get("experience_years") is not None:
                q["years"] = s["experience_years"]
            data = self.get(API + urlencode(q)).json()
            for o in data.get("objects", []):
                emp = o.get("employer") or {}
                out.append(Listing(
                    source=self.name, source_id=str(o["id"]), title=o.get("title") or o.get("candidate_title", ""),
                    company=emp.get("company_name", ""), location=o.get("locations", ""), url=o["public_url"],
                    extra={"employee_count": emp.get("employee_count"), "founded": emp.get("company_founded"),
                           "tagline": emp.get("company_tagline"), "keywords": o.get("keywords")},
                ))
        return out
    # fetch_jd: the public job page carries a schema.org JobPosting -> generic fetcher works.

"""Y Combinator startup jobs located in India (public pages; every hit is a startup)."""
from __future__ import annotations

import html
import json
import re

from .base import Listing, Source

PAGES = ["https://www.ycombinator.com/jobs/location/india",
         "https://www.ycombinator.com/jobs/role/software-engineer/india"]


class YCJobs(Source):
    name = "yc_jobs"

    def search(self, prefs: dict) -> list[Listing]:
        out: dict[str, Listing] = {}
        for url in self.cfg.get("pages", PAGES):
            page = self.get(url).text
            m = re.search(r'data-page="([^"]+)"', page)
            if not m:
                continue
            props = json.loads(html.unescape(m.group(1))).get("props", {})
            for j in props.get("jobPostings", []):
                full = "https://www.ycombinator.com" + j["url"]
                out[str(j["id"])] = Listing(
                    source=self.name, source_id=str(j["id"]), title=j["title"], company=j["companyName"],
                    location=j.get("location", ""), url=full, apply_url=j.get("applyUrl", ""), posted=j.get("createdAt", ""),
                    extra={"yc_batch": j.get("companyBatchName"), "one_liner": j.get("companyOneLiner"),
                           "salary": j.get("salaryRange"), "equity": j.get("equityRange"),
                           "min_experience": j.get("minExperience"), "company_page": "https://www.ycombinator.com" + j.get("companyUrl", ""),
                           "is_startup": True},
                )
        return list(out.values())

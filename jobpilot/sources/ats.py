"""Company career boards on Greenhouse, Lever and Ashby.

These hiring systems publish official, public JSON APIs - the most reliable source there is.
The company list lives in config/companies.yaml (add your own in profile/companies.yaml).
"""
from __future__ import annotations

import time
from datetime import datetime, timezone

from .. import config
from .base import Listing, Source, html_to_text


class ATSBoards(Source):
    name = "ats_boards"
    polite_delay = (0.2, 0.6)

    def search(self, prefs: dict) -> list[Listing]:
        out: list[Listing] = []
        for c in config.companies():
            try:
                fn = {"greenhouse": self._greenhouse, "lever": self._lever, "ashby": self._ashby}[c["ats"]]
                out += fn(c)
            except Exception as e:  # one broken board must not stop the rest
                self.errors.append(f"{c.get('name')}: {e}")
        return out

    def __init__(self, cfg):
        super().__init__(cfg)
        self.errors: list[str] = []

    def _greenhouse(self, c: dict) -> list[Listing]:
        data = self.get(f"https://boards-api.greenhouse.io/v1/boards/{c['token']}/jobs?content=true").json()
        return [Listing(
            source=self.name, source_id=str(j["id"]), title=j["title"], company=c["name"],
            location=(j.get("location") or {}).get("name", ""), url=j["absolute_url"],
            posted=j.get("first_published") or j.get("updated_at", ""),
            description=_md(j["title"], c["name"], (j.get("location") or {}).get("name", ""), html_to_text(j.get("content", ""))),
            extra={"ats": "greenhouse"},
        ) for j in data.get("jobs", [])]

    def _lever(self, c: dict) -> list[Listing]:
        data = self.get(f"https://api.lever.co/v0/postings/{c['token']}?mode=json").json()
        out = []
        for j in data:
            cat = j.get("categories") or {}
            body = [j.get("descriptionPlain") or html_to_text(j.get("description", ""))]
            for lst in j.get("lists") or []:
                body.append(f"\n{lst.get('text', '')}\n{html_to_text(lst.get('content', ''))}")
            body.append(j.get("additionalPlain") or "")
            posted = ""
            if j.get("createdAt"):
                posted = datetime.fromtimestamp(int(j["createdAt"]) / 1000, timezone.utc).isoformat()
            out.append(Listing(
                source=self.name, source_id=j["id"], title=j["text"], company=c["name"],
                location=cat.get("location", ""), url=j["hostedUrl"], apply_url=j.get("applyUrl", ""),
                posted=posted, description=_md(j["text"], c["name"], cat.get("location", ""), "\n".join(body)),
                extra={"ats": "lever", "workplace": j.get("workplaceType")},
            ))
        return out

    def _ashby(self, c: dict) -> list[Listing]:
        data = self.get(f"https://api.ashbyhq.com/posting-api/job-board/{c['token']}").json()
        out = []
        for j in data.get("jobs", []):
            if j.get("isListed") is False:
                continue
            loc = j.get("location", "") + (" (Remote)" if j.get("isRemote") else "")
            out.append(Listing(
                source=self.name, source_id=j["id"], title=j["title"], company=c["name"], location=loc,
                url=j["jobUrl"], apply_url=j.get("applyUrl", ""), posted=j.get("publishedAt", ""),
                description=_md(j["title"], c["name"], loc, j.get("descriptionPlain") or html_to_text(j.get("descriptionHtml", ""))),
                extra={"ats": "ashby"},
            ))
        return out


def _md(title: str, company: str, location: str, body: str) -> str:
    return f"# {title}\n\n- **Company:** {company}\n- **Location:** {location}\n\n{body.strip()}"

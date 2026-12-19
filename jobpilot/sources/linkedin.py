"""LinkedIn public job listings (the logged-out "guest" pages - no account is used, so no account risk).

LinkedIn's terms disallow automated access, so this source is low-volume and OFF by default;
the user opts in during /job-setup.
"""
from __future__ import annotations

from urllib.parse import quote_plus

from bs4 import BeautifulSoup

from .base import Blocked, Listing, Source, html_to_text

SEARCH = ("https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
          "?keywords={kw}&location={loc}&f_TPR=r{secs}&start={start}")
DETAIL = "https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{id}"


class LinkedIn(Source):
    name = "linkedin"
    polite_delay = (3.0, 6.0)  # LinkedIn blocks fast bursts

    def search(self, prefs: dict) -> list[Listing]:
        s = prefs["search"]
        secs = int(s.get("max_age_days", 14)) * 86400
        pages = int(self.cfg.get("pages_per_query", 1))
        locs = [l for l in s.get("locations", []) if l.lower() != "remote"] or ["India"]
        out: list[Listing] = []
        try:
            self._search(s, locs, secs, pages, out)
        except Blocked as e:  # keep what we already have; don't keep knocking
            self.errors.append(f"{e} - kept the {len(out)} jobs found before that")
        return out

    def _search(self, s: dict, locs: list, secs: int, pages: int, out: list) -> None:
        for kw in s.get("keywords", []):
            for loc in locs:
                start = 0
                for _ in range(pages):  # LinkedIn returns ~10 cards per page; `start` is a result offset
                    r = self.get(SEARCH.format(kw=quote_plus(kw), loc=quote_plus(loc + ", India" if loc.lower() != "india" else loc),
                                               secs=secs, start=start))
                    cards = self._parse(r.text)
                    out += cards
                    start += len(cards)
                    if not cards:
                        break

    def _parse(self, page: str) -> list[Listing]:
        soup = BeautifulSoup(page, "html.parser")
        out = []
        for card in soup.select("div.base-search-card"):
            urn = card.get("data-entity-urn", "")
            jid = urn.rsplit(":", 1)[-1]
            t = card.select_one(".base-search-card__title")
            c = card.select_one(".base-search-card__subtitle")
            l = card.select_one(".job-search-card__location")
            a = card.select_one("a.base-card__full-link")
            tm = card.select_one("time")
            if not (jid and t and c):
                continue
            out.append(Listing(
                source=self.name, source_id=jid, title=t.get_text(strip=True), company=c.get_text(strip=True),
                location=l.get_text(strip=True) if l else "",
                url=(a["href"].split("?")[0] if a else f"https://www.linkedin.com/jobs/view/{jid}"),
                posted=tm.get("datetime", "") if tm else "",
            ))
        return out

    def fetch_jd(self, listing: Listing) -> str:
        r = self.get(DETAIL.format(id=listing.source_id))
        soup = BeautifulSoup(r.text, "html.parser")
        body = soup.select_one(".show-more-less-html__markup")
        crit = [f"- **{h.get_text(strip=True)}:** {v.get_text(strip=True)}"
                for h, v in zip(soup.select(".description__job-criteria-subheader"),
                                soup.select(".description__job-criteria-text"))]
        return "\n".join([f"# {listing.title}", "", f"- **Company:** {listing.company}",
                          f"- **Location:** {listing.location}", *crit, "",
                          html_to_text(str(body)) if body else ""])

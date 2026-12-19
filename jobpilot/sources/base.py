"""Common interface every job source implements, plus shared HTTP + JD-extraction helpers.

To add a source: create jobpilot/sources/<name>.py with a class that subclasses Source,
set `name`, implement `search()`, optionally override `fetch_jd()`, then register it in
jobpilot/sources/__init__.py and config/sources.yaml.
"""
from __future__ import annotations

import html as htmlmod
import json
import random
import re
import time
from dataclasses import asdict, dataclass, field

import requests
from bs4 import BeautifulSoup

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/130.0 Safari/537.36")


@dataclass
class Listing:
    source: str
    title: str
    company: str
    url: str                     # posting page (for humans / JD fetch)
    location: str = ""
    source_id: str = ""
    apply_url: str = ""          # where the application is submitted, if different
    posted: str = ""             # free text or ISO date
    description: str = ""        # full JD text if the source already returned it
    extra: dict = field(default_factory=dict)  # source-specific hints (salary, batch, size...)

    def to_dict(self) -> dict:
        return asdict(self)


class Blocked(Exception):
    """The site asked us to slow down (HTTP 429, or LinkedIn's 999). Stop calling it for this run."""


class Source:
    name = "base"
    polite_delay = (1.0, 2.5)    # seconds between requests to the same site

    def __init__(self, cfg: dict):
        self.cfg = cfg or {}
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": UA, "Accept-Language": "en-IN,en;q=0.9"})
        self.blocked = False
        self.errors: list[str] = []

    # -- to implement ------------------------------------------------------------------------
    def search(self, prefs: dict) -> list[Listing]:
        raise NotImplementedError

    def fetch_jd(self, listing: Listing) -> str:
        if listing.description:
            return listing.description
        return fetch_jd_generic(listing.url, self.session)

    # -- helpers -----------------------------------------------------------------------------
    def get(self, url: str, **kw) -> requests.Response:
        time.sleep(random.uniform(*self.polite_delay))
        if self.blocked:
            raise Blocked(f"{self.name} is blocking requests for now")
        r = self.session.get(url, timeout=25, **kw)
        if r.status_code in (429, 999):
            self.blocked = True
            raise Blocked(f"{self.name} asked us to slow down (too many requests)")
        r.raise_for_status()
        return r


# ---- JD extraction --------------------------------------------------------------------------
def html_to_text(fragment: str) -> str:
    if not fragment:
        return ""
    if "&lt;" in fragment and "<" not in fragment:
        fragment = htmlmod.unescape(fragment)
    soup = BeautifulSoup(fragment, "html.parser")
    for li in soup.find_all("li"):
        li.insert_before("\n- ")
    for tag in soup.find_all(["p", "br", "div", "h1", "h2", "h3", "h4", "ul", "ol"]):
        tag.insert_after("\n")
    text = soup.get_text()
    text = re.sub(r"[ \t\xa0]+", " ", text)
    text = re.sub(r"\n\s*\n\s*\n+", "\n\n", text)
    return text.strip()


def _iter_ld(obj):
    if isinstance(obj, list):
        for o in obj:
            yield from _iter_ld(o)
    elif isinstance(obj, dict):
        yield obj
        if "@graph" in obj:
            yield from _iter_ld(obj["@graph"])


def jobposting_from_html(page: str) -> dict | None:
    """Find a schema.org JobPosting (most job sites embed one for Google Jobs)."""
    for m in re.finditer(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', page, re.S | re.I):
        try:
            data = json.loads(m.group(1).strip())
        except json.JSONDecodeError:
            continue
        for o in _iter_ld(data):
            t = o.get("@type")
            if t == "JobPosting" or (isinstance(t, list) and "JobPosting" in t):
                return o
    return None


def jobposting_to_md(jp: dict) -> str:
    org = jp.get("hiringOrganization") or {}
    org_name = org.get("name") if isinstance(org, dict) else str(org)
    locs = jp.get("jobLocation") or []
    if isinstance(locs, dict):
        locs = [locs]
    loc_txt = ", ".join(
        filter(None, [((l.get("address") or {}).get("addressLocality") if isinstance(l, dict) else str(l)) for l in locs]))
    sal = jp.get("baseSalary") or {}
    sal_txt = ""
    if isinstance(sal, dict) and sal.get("value"):
        v = sal["value"]
        sal_txt = json.dumps(v) if isinstance(v, dict) else str(v)
    lines = [f"# {jp.get('title', '')}", ""]
    for k, v in (("Company", org_name), ("Location", loc_txt), ("Employment type", jp.get("employmentType")),
                 ("Experience", jp.get("experienceRequirements")), ("Salary", sal_txt),
                 ("Posted", jp.get("datePosted")), ("Valid through", jp.get("validThrough"))):
        if v:
            lines.append(f"- **{k}:** {v if isinstance(v, str) else json.dumps(v)}")
    lines += ["", html_to_text(jp.get("description", ""))]
    return "\n".join(lines)


def page_main_text(page: str, limit: int = 15000) -> str:
    soup = BeautifulSoup(page, "html.parser")
    for t in soup(["script", "style", "noscript", "nav", "header", "footer", "svg", "form"]):
        t.decompose()
    main = soup.find("main") or soup.find("article") or soup.body or soup
    return html_to_text(str(main))[:limit]


def fetch_jd_generic(url: str, session: requests.Session | None = None) -> str:
    s = session or requests.Session()
    r = s.get(url, timeout=25, headers={"User-Agent": UA})
    r.raise_for_status()
    jp = jobposting_from_html(r.text)
    if jp:
        return jobposting_to_md(jp)
    return page_main_text(r.text)


# ---- matching helpers -----------------------------------------------------------------------
LOCATION_ALIASES = {
    "bangalore": ["bangalore", "bengaluru"],
    "bengaluru": ["bangalore", "bengaluru"],
    "gurgaon": ["gurgaon", "gurugram"],
    "gurugram": ["gurgaon", "gurugram"],
    "mumbai": ["mumbai", "bombay", "navi mumbai", "thane"],
    "delhi": ["delhi", "new delhi", "ncr", "noida", "gurgaon", "gurugram"],
    "ncr": ["delhi", "ncr", "noida", "gurgaon", "gurugram", "ghaziabad", "faridabad"],
    "chennai": ["chennai", "madras"],
    "remote": ["remote", "work from home", "wfh", "anywhere"],
    "india": ["india", "remote"],
}


ABROAD = re.compile(r"\b(us|usa|united states|uk|united kingdom|europe|eu|emea|americas|canada|germany|singapore|"
                    r"australia|dubai|uae|london|new york|san francisco|berlin|amsterdam|toronto)\b", re.I)


def location_ok(location: str, wanted: list[str]) -> bool:
    if not wanted:
        return True
    loc = (location or "").lower()
    if not loc:
        return True  # unknown location: let the agent judge from the JD
    if ABROAD.search(loc) and "india" not in loc and not any(
            a in loc for w in wanted if w.lower() not in ("remote", "india") for a in LOCATION_ALIASES.get(w.lower(), [w.lower()])):
        return False  # e.g. "Remote (US)" - remote, but not for India
    for w in wanted:
        for alias in LOCATION_ALIASES.get(w.lower(), [w.lower()]):
            if alias in loc:
                return True
    return False

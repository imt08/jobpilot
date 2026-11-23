"""Naukri - blocks plain HTTP requests, so this drives a real (Playwright) browser and reads the
search API responses the page itself makes. Uses a persistent browser profile in
workspace/.browser so a one-time manual login/captcha survives between runs.
"""
from __future__ import annotations

import json
import re

from .. import paths
from .base import Listing, Source, html_to_text, jobposting_from_html, jobposting_to_md
from ..store import slug


class Naukri(Source):
    name = "naukri"

    def _browser(self):
        from playwright.sync_api import sync_playwright
        self._pw = sync_playwright().start()
        self._ctx = self._pw.chromium.launch_persistent_context(
            str(paths.BROWSER_PROFILE), headless=bool(self.cfg.get("headless", False)),
            viewport={"width": 1280, "height": 900})
        return self._ctx

    def close(self):
        try:
            self._ctx.close()
            self._pw.stop()
        except Exception:
            pass

    def search(self, prefs: dict) -> list[Listing]:
        s = prefs["search"]
        ctx = self._browser()
        page = ctx.new_page()
        found: dict[str, Listing] = {}

        def on_response(resp):
            if "/jobapi/v3/search" in resp.url and resp.status == 200:
                try:
                    for j in resp.json().get("jobDetails", []):
                        loc = next((p.get("label", "") for p in j.get("placeholders", []) if p.get("type") == "location"), "")
                        url = j.get("jdURL", "")
                        if url.startswith("/"):
                            url = "https://www.naukri.com" + url
                        found[str(j.get("jobId"))] = Listing(
                            source=self.name, source_id=str(j.get("jobId")), title=j.get("title", ""),
                            company=j.get("companyName", ""), location=loc, url=url,
                            posted=j.get("footerPlaceholderLabel", ""),
                            extra={"snippet": html_to_text(j.get("jobDescription", ""))[:400]})
                except Exception:
                    pass

        page.on("response", on_response)
        locs = [l for l in s.get("locations", []) if l.lower() not in ("remote", "india")]
        exp = s.get("experience_years")
        for kw in s.get("keywords", []):
            for loc in (locs or [None]):
                url = f"https://www.naukri.com/{slug(kw, 60)}-jobs" + (f"-in-{slug(loc)}" if loc else "")
                if exp is not None:
                    url += f"?experience={exp}"
                if self.cfg.get("days"):
                    url += ("&" if "?" in url else "?") + f"jobAge={self.cfg['days']}"
                try:
                    page.goto(url, wait_until="domcontentloaded", timeout=45000)
                    page.wait_for_timeout(4000)
                except Exception:
                    continue
        self._page = page
        return list(found.values())

    def fetch_jd(self, listing: Listing) -> str:
        if not getattr(self, "_ctx", None):
            self._browser()
            self._page = self._ctx.new_page()
        self._page.goto(listing.url, wait_until="domcontentloaded", timeout=45000)
        self._page.wait_for_timeout(2500)
        html = self._page.content()
        jp = jobposting_from_html(html)
        if jp:
            return jobposting_to_md(jp)
        m = re.search(r'<section[^>]+class="[^"]*job-desc[^"]*"[^>]*>(.*?)</section>', html, re.S)
        body = html_to_text(m.group(1)) if m else ""
        if not body:
            raise RuntimeError("Could not read the job description (maybe a captcha/login wall).")
        return f"# {listing.title}\n\n- **Company:** {listing.company}\n- **Location:** {listing.location}\n\n{body}"

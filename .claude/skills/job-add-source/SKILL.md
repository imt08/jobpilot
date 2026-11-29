---
name: job-add-source
description: Add a new job site or a company's careers page as a job source. Use for /job-add-source <site>, "add naukri/wellfound/indeed", "watch <company>'s careers page".
---

# /job-add-source

## A company's careers page (most common, easiest)
1. Find the company's careers page and look for the hiring system in its links:
   `boards.greenhouse.io/<token>` or `job-boards.greenhouse.io/<token>` -> greenhouse,
   `jobs.lever.co/<token>` -> lever, `jobs.ashbyhq.com/<token>` -> ashby.
2. Verify it returns jobs: greenhouse `https://boards-api.greenhouse.io/v1/boards/<token>/jobs`,
   lever `https://api.lever.co/v0/postings/<token>?mode=json`, ashby `https://api.ashbyhq.com/posting-api/job-board/<token>`.
3. Append `- {name: <Company>, ats: <greenhouse|lever|ashby>, token: <token>}` to `profile/companies.yaml`.
4. If the company uses another system (Workday, SmartRecruiters, own site), say it isn't supported yet and
   offer to build a source for it (B).

## B. A new job site
1. Investigate before writing code: fetch a search page with a normal browser User-Agent. Look for, in order:
   a public JSON API the page calls, a schema.org `JobPosting`/`ItemList` in `application/ld+json`,
   embedded JSON (`__NEXT_DATA__`, `data-page`), plain HTML. If plain requests get 403/406/captcha, it needs
   a browser-based source (copy the pattern of `jobpilot/sources/naukri.py`).
2. Create `jobpilot/sources/<name>.py`: subclass `Source` from `base.py`, set `name`, implement
   `search(prefs) -> list[Listing]` using `prefs["search"]` keywords/locations; override `fetch_jd` only if
   the generic one (JSON-LD JobPosting, then page text) doesn't work. Use `self.get()` (polite delays).
3. Register it in `jobpilot/sources/__init__.py` (REGISTRY) and `config/sources.yaml` (status, method, note).
4. Test: `uv run jobpilot discover --only <name> --dry-run` - it must list sensible jobs. Then check one JD:
   the generic fetcher or your fetch_jd must return the real description (> 300 chars).
5. Enable it in `profile/sources.yaml` if the user wants it. Tell them in one line how it works and any caveats
   (terms of service, browser window, captchas).
Respect robots/ToS concerns: keep volumes low and never log in with the user's account without asking.

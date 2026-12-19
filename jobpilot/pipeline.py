"""The per-job state machine. Code owns order and validation; agents do only the thinking.

  new ──(fit check: fit.json, no web)──► screened ──(company: company.json)──► analyzed ──(tailor)──► ready_for_review
   │                                        │   └─ company already in the index: code fills company.json, no agent work
   └─ low score / wrong role / location / seniority ──► low_fit            any step fails 3x ──► needs_attention

`jobpilot complete <id> <step>` is the only way forward: it validates the agent's files and
refuses to advance (printing exactly what is wrong) until they are correct. The review page reads
analysis.json, which code merges from fit.json + company.json + tailor.json.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

from . import companies, config, paths, resume, store

FLAGS = ("AUTO", "BIG_CO", "STARTUP")
STEPS = {"fit": store.NEW, "company": store.SCREENED, "tailor": store.ANALYZED}
STEP_OF = {v: k for k, v in STEPS.items()}
SENIORITY = ("match", "above", "below")
FIT_KB_SKIP = ("stories.md", "answers.md")  # not needed to judge fit (used later for letters / forms)


# ---- what needs doing -------------------------------------------------------------------------
def _passed_fit(s: dict) -> bool:
    return any(h["stage"] in (store.SCREENED, store.ANALYZED) for h in s.get("history", []))


def progress(run: dict | None = None, jobs: list[dict] | None = None) -> dict:
    """Where the current run stands against its target of good jobs."""
    run = run or store.current_run() or {}
    jobs = jobs if jobs is not None else store.all_jobs()
    target = run.get("target") or config.good_jobs_target()
    cap = run.get("check_limit") or config.check_limit(target)
    mine = [j for j in jobs if j.get("fit_run") and j.get("fit_run") == run.get("id")]
    return {"target": target, "check_limit": cap, "checked": sum(1 for j in mine if j["stage"] != store.NEW),
            "handed_out": len(mine), "passed": sum(1 for j in mine if _passed_fit(j)),
            "queued": sum(1 for j in jobs if j["stage"] == store.NEW and j.get("fit_run") != run.get("id"))}


def next_batch() -> dict:
    """Jobs that need an agent now, and whether the run is done. Code decides when to stop:
    once `target` jobs passed the fit check, or `check_limit` jobs were handed out, or the queue is empty.
    Jobs already past the fit check are always finished. Queued jobs not needed stay for the next run."""
    run = store.current_run() or {}
    jobs = store.all_jobs()
    par = int(config.preferences()["limits"]["max_parallel_agents"])
    p = progress(run, jobs)
    item = lambda s: {"id": s["id"], "company": s["company"], "title": s["title"], "stage": s["stage"],
                      "step": STEP_OF[s["stage"]]}
    later = [s for s in jobs if s["stage"] in (store.SCREENED, store.ANALYZED)]
    waiting = [s for s in jobs if s["stage"] == store.NEW and s.get("fit_run") == run.get("id")]  # agent didn't finish
    need = p["target"] - p["passed"] - len(waiting)
    room = p["check_limit"] - p["handed_out"]
    from .usage import pass_rate  # most jobs fail the fit check: start enough to likely cover what's still needed
    want = math.ceil(need / max(pass_rate(), 0.05)) if need > 0 else 0
    give = max(0, min(par - len(later) - len(waiting), want, room))
    queue = sorted((s for s in jobs if s["stage"] == store.NEW and s.get("fit_run") != run.get("id")),
                   key=lambda s: s.get("queued_at") or 0)
    from .discover import title_ok  # the user may have changed their title filters since these were queued
    search = config.preferences()["search"]
    for s in [s for s in queue if not title_ok(s["title"], search)]:
        store.set_stage(s, store.DISMISSED, "no longer matches your title filters - removed from the queue")
        queue.remove(s)
    fresh = queue[:give]
    for s in fresh:  # claim them for this run
        s.update(fit_run=run.get("id"), handed_at=store.now())
        store.save(s)
    batch = [item(s) for s in later + waiting + fresh]
    done = None
    if not batch:
        p = progress(run)
        done = ("target" if p["passed"] >= p["target"] else "check_limit" if p["handed_out"] >= p["check_limit"]
                else "queue_empty")
    return {"jobs": batch, "progress": progress(run), "done": done}


def _rel(p) -> str:
    return str(Path(p).relative_to(paths.ROOT)).replace("\\", "/")


def _is_big(s: dict) -> bool:
    return config.normalize_company(s["company"]) in config.big_companies()


# ---- the brief an agent follows ------------------------------------------------------------------
def brief(job_id: str) -> str:
    s = store.load(job_id)
    d = store.job_dir(job_id)
    hints = json.dumps(s.get("source_extra") or {}, ensure_ascii=False)
    head = f"""# Job brief: {s['company']} - {s['title']}
job id: {job_id}   stage: {s['stage']}   folder: {_rel(d)}
posting: {s['url']}
source hints: {hints}

Ground rules (non-negotiable):
- Use ONLY facts from the knowledge base and the base resumes. Never invent employers, titles, dates,
  numbers, degrees or skills. If the JD wants something the person doesn't have, list it as a gap.
- Read the JD from {_rel(d / 'jd.md')} (already scraped).
- Run the `complete` command at the end of the step; if it prints errors, fix them and run it again.
"""
    if s["stage"] == store.NEW:
        return head + _brief_fit(s, d)
    if s["stage"] == store.SCREENED:
        return head + _brief_company(s, d)
    if s["stage"] == store.ANALYZED:
        return head + _brief_tailor(s, d)
    return head + f"\nNothing to do: job is at stage '{s['stage']}'."


def _brief_fit(s: dict, d: Path) -> str:
    prefs = config.preferences()
    lim = prefs["limits"]
    kb = sorted(_rel(p) for p in paths.KB.glob("*.md") if p.name not in FIT_KB_SKIP)
    sen = ("- seniority is not \"match\" (the person chose to skip jobs above or below their level)\n"
           if lim["close_on_seniority_mismatch"] else "")
    return f"""
## Step 1 of 3 - fit check  (then: uv run jobpilot complete {s['id']} fit)

NO web searches, NO company research in this step - judge the fit from the JD and the person's profile only.
Read: {_rel(d / 'jd.md')}, {', '.join(kb) or '(knowledge base missing!)'}, profile/preferences.yaml

Write {_rel(d / 'fit.json')} with exactly these keys:
{{
  "jd": {{"role_summary": "2-3 sentences", "seniority": "e.g. mid / senior", "experience_required": "as stated, e.g. 4-7 years",
          "location": "", "work_mode": "onsite|hybrid|remote|unknown", "salary": "as listed or ''",
          "must_have": ["..."], "nice_to_have": ["..."], "responsibilities": ["..."]}},
  "role_match": true,      // false if this is clearly not the kind of role the person does / wants
  "location_ok": true,     // false if the JD's location or work mode rules the person out (check about.md, preferences)
  "seniority": "match",    // match | above (needs clearly more experience than the person has) | below (clearly junior for them)
  "fit": {{"score": 0-100, "verdict": "one line: the main reason for the score",
           "strengths": ["JD requirement -> matching fact from the KB (file)"], "gaps": ["JD requirement the KB doesn't show"]}}
}}
Score against the must-haves first, then the nice-to-haves.

The job is closed as low fit (and you stop) if ANY of these is true:
- fit.score < {lim['min_fit_score']}
- role_match or location_ok is false
{sen}For a job that will be closed, strengths and gaps may be [] - the verdict is enough. For a job that passes, fill both.
"""


def _brief_company(s: dict, d: Path) -> str:
    fl = config.preferences()["flags"]
    known = companies.lookup(s["company"])
    known_txt = ""
    if known:
        clean = {k: v for k, v in known.items() if not k.startswith("_") and v not in (None, "", [])}
        known_txt = (f"\nAlready known about this company (from the {known['_where']} company index, checked "
                     f"{known['_age_days']} days ago) - reuse it, only research what is missing or likely out of date:\n"
                     f"{json.dumps(clean, indent=1, ensure_ascii=False)}\n")
    big = _is_big(s)
    yc = bool((s.get("source_extra") or {}).get("yc_batch"))
    return f"""
## Step 2 of 3 - company  (then: uv run jobpilot complete {s['id']} company)

The fit check passed. Now find out who the company is. Keep it short: 1-3 web searches
(official site, LinkedIn / Crunchbase / Tracxn / YC page, recent news). Check the source hints above first -
they may already give the employee count, founded year or YC batch.
{known_txt}
{"This company is on the BIG company list -> flag is BIG_CO. Just fill the basic facts (one search is enough), no founders." if big else ""}
{"This job came from YC jobs, so the company is a YC startup - check its stage and size, it is most likely STARTUP." if yc and not big else ""}

Flag rules:
- BIG_CO  : on the big-company list, or roughly >= {fl['big_company_min_employees']} employees, or a well-known large brand.
- STARTUP : early-stage - funding stage in {fl['startup_stages']} or <= {fl['startup_max_employees']} employees.
            Then also find the founders: name, title, LinkedIn URL, and an email ONLY if it is publicly
            listed somewhere (give the URL where you saw it in email_source). Never guess email patterns.
- AUTO    : everything else.

Write {_rel(d / 'company.json')} with exactly these keys:
{{
  "company": {{"name": "", "website": "", "what_they_do": "", "employees": "e.g. 50-100", "stage": "seed|series a|...|public|unknown",
               "funding": "", "founded": "", "hq": "", "sources": ["urls you used"]}},
  "flag": "AUTO|BIG_CO|STARTUP",
  "flag_reason": "",
  "founders": [{{"name": "", "title": "", "linkedin": "", "email": null, "email_source": null, "source_url": ""}}],
  "next_steps": ["concrete actions for the person, e.g. 'ask X for a referral'"]
}}
(founders may be [] unless flag is STARTUP. If a STARTUP's founders truly can't be found after a few searches,
 leave founders [] and add "founders_note": "where you searched". Never change the flag to get past a check.)
Code saves the company facts to the company index, so the next job at this company skips this step.
"""


def _brief_tailor(s: dict, d: Path) -> str:
    a = _analysis(s["id"])
    res_lines = "\n".join(
        f"  - {r['file']} (rank {r['rank']}; use for: {', '.join(r['use_for']) or 'any'}"
        f"{'; NOT editable - pdf' if not r['editable'] else ''}){' - ' + r['notes'] if r['notes'] else ''}"
        for r in resume.base_resumes()) or "  (none!)"
    startup = a.get("flag") == "STARTUP"
    kb = sorted(_rel(p) for p in paths.KB.glob("*.md"))
    return f"""
## Step 3 of 3 - tailor  (then: uv run jobpilot complete {s['id']} tailor)

Read: {_rel(d / 'analysis.json')} (flag {a.get('flag')}, fit {a['fit']['score']} - use its strengths and gaps),
the JD, and the knowledge base: {', '.join(kb)}.

1. Pick the best base resume for this JD from:
{res_lines}
   Write {_rel(d / 'tailor.json')}: {{"resume_choice": "<file name from the list>", "why": "one line"}}
2. Resume - depends on the chosen file's type:
   - .docx: do NOT edit it. Run `uv run jobpilot resume dump "<file>"` to see its numbered paragraphs, then write
     {_rel(d / 'resume_edits.json')}:
       {{"replace": {{"p12": "new text"}}, "insert_after": {{"p15": ["new bullet"]}}, "delete": ["p20"], "move_after": {{"p30": "p18"}}}}
     (all keys optional; ids from the dump; inserted paragraphs copy the formatting of the anchor paragraph).
   - .tex: copy profile/resumes/<file> to {_rel(d / 'resume.tex')} and edit that copy. Keep the preamble/layout.
   - .pdf: can't be edited - write resume_edits.json as {{}} and say so in changes.md.
   Never change the name/contact lines. Tailor for THIS JD: lead with the must-haves the person has (the
   strengths), swap in more relevant bullets from the knowledge base, sharpen the summary/skills line.
   Same facts, better emphasis. It must not get longer than the base resume (page count is checked).
3. {_rel(d / 'changes.md')}: one bullet per change: what changed, why (JD requirement), and `source:` the KB file
   the fact came from. Every bullet needs a `source:`.
4. {_rel(d / 'cover_letter.md')}: 180-350 words, addressed to the company, specific to the role and company
   (use the company facts in analysis.json), grounded in KB facts (stories.md is good material). Plain markdown,
   no placeholders like [Name] or brackets. Sign off with the person's name from the KB.
{f'''5. {_rel(d / 'outreach_email.md')} (if no founder was found, address it to the company's hiring/careers contact): short personal email (90-160 words) to the founder(s):
   first line `Subject: ...`, then the email. Why this company, one concrete relevant proof point, a clear ask.''' if startup else ''}
Then run the complete command. It renders the PDFs and checks them.
"""


# ---- validation + advancing --------------------------------------------------------------------
def _read_json(p: Path, errs: list) -> dict | None:
    if not p.exists():
        errs.append(f"{p.name} is missing")
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        errs.append(f"{p.name} is not valid JSON: {e}")
        return None


def _analysis(job_id: str) -> dict:
    p = store.job_dir(job_id) / "analysis.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _save_analysis(job_id: str, a: dict) -> None:
    (store.job_dir(job_id) / "analysis.json").write_text(json.dumps(a, indent=1, ensure_ascii=False), encoding="utf-8")


def close_reasons(f: dict) -> list[str]:
    """Why the fit check closes this job (empty = it passes). Code decides, from the agent's answers."""
    lim = config.preferences()["limits"]
    why = []
    if f["fit"]["score"] < lim["min_fit_score"]:
        why.append(f"fit {f['fit']['score']} < {lim['min_fit_score']}")
    if f.get("role_match") is False:
        why.append("not the right kind of role")
    if f.get("location_ok") is False:
        why.append("location / work mode doesn't work")
    if lim["close_on_seniority_mismatch"] and f.get("seniority") != "match":
        why.append("needs more experience than you have" if f.get("seniority") == "above" else "too junior for you")
    return why


def validate_fit(s: dict) -> tuple[list[str], dict | None]:
    errs: list[str] = []
    f = _read_json(store.job_dir(s["id"]) / "fit.json", errs)
    if f is None:
        return errs, None
    for k in ("jd", "role_match", "location_ok", "seniority", "fit"):
        if k not in f:
            errs.append(f"fit.json: missing key '{k}'")
    if errs:
        return errs, f
    score = f["fit"].get("score")
    if not isinstance(score, (int, float)) or isinstance(score, bool) or not 0 <= score <= 100:
        return errs + ["fit.score must be a number 0-100"], f
    for k in ("role_match", "location_ok"):
        if not isinstance(f[k], bool):
            errs.append(f"{k} must be true or false")
    if f["seniority"] not in SENIORITY:
        errs.append(f"seniority must be one of {SENIORITY}")
    if not (f["fit"].get("verdict") or "").strip():
        errs.append("fit.verdict is empty")
    for k in ("role_summary", "must_have"):
        if not f["jd"].get(k):
            errs.append(f"jd.{k} is empty")
    if not errs and not close_reasons(f) and not f["fit"].get("strengths"):
        errs.append("this job passes the fit check, so fit.strengths must list the matching facts (and gaps what's missing)")
    return errs, f


def validate_company(s: dict) -> tuple[list[str], dict | None]:
    errs: list[str] = []
    c = _read_json(store.job_dir(s["id"]) / "company.json", errs)
    if c is None:
        return errs, None
    for k in ("company", "flag"):
        if k not in c:
            errs.append(f"company.json: missing key '{k}'")
    if errs:
        return errs, c
    if c["flag"] not in FLAGS:
        errs.append(f"flag must be one of {FLAGS}")
    if not (c["company"].get("what_they_do") or "").strip():
        errs.append("company.what_they_do is empty - research the company")
    if _is_big(s) and c["flag"] != "BIG_CO":
        errs.append(f"{s['company']} is on the big-company list: flag must be BIG_CO")
    if c["flag"] == "STARTUP":
        f = c.get("founders") or []
        if not f and not (c.get("founders_note") or "").strip():
            errs.append("flag is STARTUP but founders is empty - find founders, or if you really can't, "
                        "set founders_note to where you searched (never change the flag to avoid this)")
        for x in f:
            if not x.get("name") or not x.get("source_url"):
                errs.append("each founder needs name and source_url")
            if x.get("email") and not x.get("email_source"):
                errs.append(f"founder {x.get('name')}: email given without email_source - only publicly listed emails")
    return errs, c


def _company_from_index(s: dict) -> dict | None:
    """company.json content from the index when it's fresh and complete enough to skip research."""
    e = companies.lookup(s["company"])
    if not (companies.is_fresh(e) and companies.is_complete(e)):
        return None
    flag = "BIG_CO" if _is_big(s) else e["flag"]
    info = {k: e.get(k) for k in ("name", "website", "what_they_do", "employees", "stage", "funding", "founded", "hq", "sources")}
    return {"company": info, "flag": flag, "flag_reason": e.get("flag_reason", ""), "founders": e.get("founders") or [],
            "founders_note": e.get("founders_note", ""), "next_steps": [],
            "from_index": f"{e['_where']} index, checked {e.get('checked_at')}"}


def _apply_company(s: dict, c: dict) -> None:
    a = _analysis(s["id"])
    a.update(company=c["company"], flag=c["flag"], flag_reason=c.get("flag_reason", ""),
             founders=c.get("founders") or [], next_steps=c.get("next_steps") or [])
    if c.get("founders_note"):
        a["founders_note"] = c["founders_note"]
    _save_analysis(s["id"], a)
    render_summary(s, a)
    s.update(flag=c["flag"], company_info=c["company"], next_action="; ".join((c.get("next_steps") or [])[:2]))


def _contact_lines(text: str) -> list[str]:
    found = re.findall(r"[\w.+-]+@[\w-]+\.[\w.]+", text) + re.findall(r"\+?\d[\d \-]{8,}\d", text)
    return [re.sub(r"\D", "", x) if "@" not in x else x.lower() for x in found]


def validate_and_render_tailoring(s: dict, a: dict) -> list[str]:
    d = store.job_dir(s["id"])
    errs: list[str] = []
    choice = a["resume_choice"]
    base = paths.RESUMES / choice
    ext = base.suffix.lower()
    out_pdf = d / "resume.pdf"
    try:
        if ext == ".docx":
            edits = _read_json(d / "resume_edits.json", errs)
            if edits is None:
                return errs
            dst = d / "resume.docx"
            warns = resume.apply_docx_edits(base, edits, dst)
            errs += [f"resume_edits.json: {w}" for w in warns]
            if errs:
                return errs
            resume.docx_to_pdf(dst, out_pdf)
        elif ext == ".tex":
            tex = d / "resume.tex"
            if not tex.exists():
                return ["resume.tex is missing (copy the base resume there and edit it)"]
            resume.tex_to_pdf(tex, out_pdf)
        else:
            import shutil
            shutil.copy(base, out_pdf)
    except Exception as e:
        return [f"resume render failed: {e}"]

    # checks on the rendered resume
    base_pages = resume.base_page_count(choice)
    pages = resume.pdf_pages(out_pdf)
    if pages > base_pages:
        errs.append(f"tailored resume is {pages} pages but the base is {base_pages} - cut or shorten bullets")
    new_txt = resume.pdf_text(out_pdf)
    for c in _contact_lines(resume.text_of(base)):
        hay = new_txt.lower() if "@" in c else re.sub(r"\D", "", new_txt)
        if c not in hay:
            errs.append(f"contact detail '{c}' from the base resume is missing in the tailored one - don't touch contact info")

    ch = d / "changes.md"
    if not ch.exists():
        errs.append("changes.md is missing")
    else:
        bullets = [l for l in ch.read_text(encoding="utf-8").splitlines() if l.strip().startswith(("-", "*"))]
        if ext != ".pdf" and not bullets:
            errs.append("changes.md has no bullets")
        bad = [b for b in bullets if "source:" not in b.lower()]
        if bad:
            errs.append(f"changes.md: {len(bad)} bullet(s) have no 'source:' (e.g. {bad[0][:80]!r})")

    cl = d / "cover_letter.md"
    if not cl.exists():
        errs.append("cover_letter.md is missing")
    else:
        txt = cl.read_text(encoding="utf-8")
        words = len(txt.split())
        if not 150 <= words <= 420:
            errs.append(f"cover letter is {words} words - keep it 180-350")
        if re.search(r"\[[^\]]+\]|\{[^}]+\}|<[A-Za-z ]+>", txt):
            errs.append("cover letter still has a placeholder like [..] {..} or <..>")
        first = config.normalize_company(s["company"]).split(" ")[0]
        if first and first not in txt.lower():
            errs.append(f"cover letter never mentions the company ({s['company']})")
    if a.get("flag") == "STARTUP":
        oe = d / "outreach_email.md"
        if not oe.exists():
            errs.append("outreach_email.md is missing (flag is STARTUP)")
        elif not oe.read_text(encoding="utf-8").lstrip().lower().startswith("subject:"):
            errs.append("outreach_email.md must start with 'Subject: ...'")
    if errs:
        return errs
    try:
        resume.markdown_to_pdf(cl.read_text(encoding="utf-8"), d / "cover_letter.pdf")
    except Exception as e:
        errs.append(f"cover letter PDF failed: {e}")
    return errs


def render_summary(s: dict, a: dict) -> None:
    j, c, f = a.get("jd") or {}, a.get("company") or {}, a.get("fit") or {}
    lines = [f"# {s['company']} - {s['title']}", ""]
    if a.get("flag"):
        lines.append(f"**Flag:** {a['flag']} ({a.get('flag_reason', '')})  ")
    lines += [f"**Fit:** {f.get('score')}/100 - {f.get('verdict', '')}  ",
              f"**Location:** {j.get('location') or s.get('location')} ({j.get('work_mode', '')})  ",
              f"**Posting:** {s['url']}", ""]
    if a.get("closed_because"):
        lines += [f"**Closed by the fit check:** {'; '.join(a['closed_because'])}", ""]
    lines += ["## Role", j.get("role_summary", ""), "",
              "**Must have:** " + "; ".join(j.get("must_have", [])), "",
              "**Nice to have:** " + "; ".join(j.get("nice_to_have", [])), ""]
    if c:
        lines += ["## Company", f"{c.get('what_they_do', '')}", "",
                  f"Employees: {c.get('employees', '?')} · Stage: {c.get('stage', '?')} · Funding: {c.get('funding', '?')} · "
                  f"Founded: {c.get('founded', '?')} · HQ: {c.get('hq', '?')} · {c.get('website', '')}", ""]
    if f.get("strengths") or f.get("gaps"):
        lines += ["## Fit", "**Strengths:**", *[f"- {x}" for x in f.get("strengths", [])], "**Gaps:**",
                  *[f"- {x}" for x in f.get("gaps", [])], ""]
    if a.get("founders"):
        lines += ["## Founders / contacts", *[
            f"- {x['name']} ({x.get('title', '')}) {x.get('linkedin', '')} {('· ' + x['email'] + ' (source: ' + str(x.get('email_source')) + ')') if x.get('email') else ''}"
            for x in a["founders"]], ""]
    if a.get("next_steps"):
        lines += ["## Next steps", *[f"- {x}" for x in a["next_steps"]]]
    (store.job_dir(s["id"]) / "summary.md").write_text("\n".join(lines), encoding="utf-8")


def complete(job_id: str, step: str) -> tuple[bool, list[str]]:
    s = store.load(job_id)
    if step == "analyze":  # old name of step 1
        step = "fit"
    expected = STEPS.get(step)
    if expected is None:
        return False, [f"unknown step '{step}' (use {', '.join(STEPS)})"]
    if s["stage"] != expected:
        return False, [f"job is at stage '{s['stage']}', step '{step}' needs stage '{expected}'. "
                       f"Run `uv run jobpilot brief {job_id}` to see what to do next."]
    s.setdefault("attempts", {})
    if step == "fit":
        return _complete_fit(s)
    if step == "company":
        errs, c = validate_company(s)
        if errs:
            return _failed(s, step, errs)
        companies.save_local(s["company"], c["company"], c["flag"], c.get("flag_reason", ""),
                             c.get("founders") or [], c.get("founders_note", ""))
        _apply_company(s, c)
        store.set_stage(s, store.ANALYZED, f"company researched, flag {c['flag']}")
        return True, [f"company accepted (saved to the company index) - next: `uv run jobpilot brief {job_id}` for the tailor step"]
    return _complete_tailor(s)


def _complete_fit(s: dict) -> tuple[bool, list[str]]:
    job_id = s["id"]
    errs, f = validate_fit(s)
    if errs:
        return _failed(s, "fit", errs)
    why = close_reasons(f)
    a = {"jd": f["jd"], "fit": f["fit"], "role_match": f["role_match"], "location_ok": f["location_ok"],
         "seniority": f["seniority"]}
    if why:
        a.update(flag="SKIP", closed_because=why)
        _save_analysis(job_id, a)
        render_summary(s, a)
        s.update(flag="SKIP", fit=f["fit"]["score"])
        store.set_stage(s, store.LOW_FIT, f"{'; '.join(why)}: {f['fit'].get('verdict', '')}")
        return True, ["closed as low fit - nothing more to do for this job"]
    _save_analysis(job_id, a)
    s["fit"] = f["fit"]["score"]
    store.set_stage(s, store.SCREENED, f"fit {f['fit']['score']} - passed the fit check")
    c = _company_from_index(s)
    if c:
        (store.job_dir(job_id) / "company.json").write_text(json.dumps(c, indent=1, ensure_ascii=False), encoding="utf-8")
        _apply_company(s, c)
        store.set_stage(s, store.ANALYZED, f"company already known ({c['from_index']}), flag {c['flag']}")
        return True, [f"fit check passed; the company is already in the company index, so no research is needed - "
                      f"next: `uv run jobpilot brief {job_id}` for the tailor step"]
    return True, [f"fit check passed - next: `uv run jobpilot brief {job_id}` for the company step"]


def _complete_tailor(s: dict) -> tuple[bool, list[str]]:
    job_id = s["id"]
    errs: list[str] = []
    a = _analysis(job_id)
    t = store.job_dir(job_id) / "tailor.json"
    if t.exists():
        tj = _read_json(t, errs)
        choice = (tj or {}).get("resume_choice")
    else:
        choice = a.get("resume_choice")  # jobs analyzed before the 3-step flow
        if not choice:
            errs.append("tailor.json is missing")
    names = [r["file"] for r in resume.base_resumes()]
    if not errs and choice not in names:
        errs.append(f"tailor.json: resume_choice '{choice}' is not one of {names}")
    if errs:
        return _failed(s, "tailor", errs)
    a["resume_choice"] = choice
    _save_analysis(job_id, a)
    errs = validate_and_render_tailoring(s, a)
    if errs:
        return _failed(s, "tailor", errs)
    render_summary(s, a)
    store.set_stage(s, store.READY, "resume + cover letter rendered")
    return True, ["done - job is ready for the user's review"]


def _failed(s: dict, step: str, errs: list[str]) -> tuple[bool, list[str]]:
    s["attempts"][step] = s["attempts"].get(step, 0) + 1
    store.save(s)
    store.event("validation_failed", job=s["id"], step=step, attempt=s["attempts"][step], errors=errs)
    store.job_log(s["id"], f"{step} check failed (attempt {s['attempts'][step]}): " + " | ".join(errs))
    return False, errs


def fail(job_id: str, reason: str) -> None:
    s = store.load(job_id)
    if s["stage"] not in store.AGENT_STAGES:
        raise SystemExit(f"Not marked failed: job is already at '{s['stage']}' (only jobs still being prepared can fail).")
    store.set_stage(s, store.NEEDS_ATTENTION, reason, error=reason)


def retry(job_id: str) -> None:
    """Put a needs_attention job back to the last agent stage it reached."""
    s = store.load(job_id)
    reached = [h["stage"] for h in s.get("history", []) if h["stage"] in store.AGENT_STAGES]
    back = reached[-1] if reached else store.NEW
    s["attempts"] = {}
    store.set_stage(s, back, "retry requested", error="")

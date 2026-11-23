"""The per-job state machine. Code owns order and validation; agents do only the thinking.

  new ──(agent: analysis.json)──► analyzed ──(agent: resume edits + letter)──► [code renders PDFs] ──► ready_for_review
             │                                                                    │
             └─ fit < min_fit / flag SKIP ──► low_fit       any step fails twice ─┴─► needs_attention

`jobpilot complete <id> <step>` is the only way forward: it validates the agent's files and
refuses to advance (printing exactly what is wrong) until they are correct.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import config, paths, resume, store

FLAGS = ("AUTO", "BIG_CO", "STARTUP", "SKIP")


# ---- what needs doing -------------------------------------------------------------------------
def pending(limit: int | None = None) -> list[dict]:
    todo = []
    for s in store.all_jobs():
        if s["stage"] in store.AGENT_STAGES:
            todo.append({"id": s["id"], "company": s["company"], "title": s["title"], "stage": s["stage"],
                         "step": "analyze" if s["stage"] == store.NEW else "tailor"})
    return todo[:limit] if limit else todo


# ---- the brief an agent follows ------------------------------------------------------------------
def brief(job_id: str) -> str:
    s = store.load(job_id)
    d = store.job_dir(job_id)
    prefs = config.preferences()
    rel = lambda p: str(Path(p).relative_to(paths.ROOT)).replace("\\", "/")
    kb_files = sorted(rel(p) for p in paths.KB.glob("*.md"))
    resumes = resume.base_resumes()
    res_lines = "\n".join(
        f"  - {r['file']} (rank {r['rank']}; use for: {', '.join(r['use_for']) or 'any'}"
        f"{'; NOT editable - pdf' if not r['editable'] else ''}){' - ' + r['notes'] if r['notes'] else ''}"
        for r in resumes) or "  (none!)"
    fl = prefs["flags"]
    big = config.normalize_company(s["company"]) in config.big_companies()
    hints = json.dumps(s.get("source_extra") or {}, ensure_ascii=False)

    head = f"""# Job brief: {s['company']} - {s['title']}
job id: {job_id}   stage: {s['stage']}   folder: {rel(d)}
posting: {s['url']}
source hints: {hints}

Ground rules (non-negotiable):
- Use ONLY facts from the knowledge base and the base resumes. Never invent employers, titles, dates,
  numbers, degrees or skills. If the JD wants something the person doesn't have, list it as a gap.
- Read the JD from {rel(d / 'jd.md')} (already scraped). Use the web only for company research.
- Work in this order and run each `complete` command; if it prints errors, fix them and run it again.
"""
    if s["stage"] == store.NEW:
        return head + f"""
## Step 1 - analyze  (then: uv run jobpilot complete {job_id} analyze)

Read: {rel(d / 'jd.md')}, {', '.join(kb_files) or '(knowledge base missing!)'}, profile/preferences.yaml
Research the company with a few web searches (official site, LinkedIn/Crunchbase/Tracxn/YC page, news):
size (employees), funding stage, total funding, founded year, HQ, what they do.
{"This company is on the BIG company list -> flag must be BIG_CO." if big else ""}

Flag rules:
- BIG_CO  : on the big-company list, or roughly >= {fl['big_company_min_employees']} employees, or a well-known large brand.
- STARTUP : early-stage - funding stage in {fl['startup_stages']} or <= {fl['startup_max_employees']} employees.
            Then also find the founders: name, title, LinkedIn URL, and an email ONLY if it is publicly
            listed somewhere (give the URL where you saw it in email_source). Never guess email patterns.
- SKIP    : clearly wrong role, wrong location, or seniority far off.
- AUTO    : everything else.

Pick the best base resume for this JD from:
{res_lines}

Write {rel(d / 'analysis.json')} with exactly these keys:
{{
  "jd": {{"role_summary": "2-3 sentences", "seniority": "", "experience_required": "", "location": "",
          "work_mode": "onsite|hybrid|remote|unknown", "salary": "as listed or ''",
          "must_have": ["..."], "nice_to_have": ["..."], "responsibilities": ["..."]}},
  "company": {{"name": "", "website": "", "what_they_do": "", "employees": "e.g. 50-100", "stage": "seed|series a|...|public|unknown",
               "funding": "", "founded": "", "hq": "", "sources": ["urls you used"]}},
  "fit": {{"score": 0-100, "strengths": ["matching facts from the KB"], "gaps": ["..."], "verdict": "one line"}},
  "flag": "AUTO|BIG_CO|STARTUP|SKIP",
  "flag_reason": "",
  "resume_choice": "file name from the list above",
  "founders": [{{"name": "", "title": "", "linkedin": "", "email": null, "email_source": null, "source_url": ""}}],
  "next_steps": ["concrete actions for the person, e.g. 'ask X for a referral'"]
}}
(founders may be [] unless flag is STARTUP. If a STARTUP's founders truly can't be found after a few searches,
 leave founders [] and add "founders_note": "where you searched". Never change the flag to get past a check.)
If fit.score < {prefs['limits']['min_fit_score']} or flag is SKIP, `complete` will close the job - stop there.
Otherwise continue with the tailor step in this same brief: run `uv run jobpilot brief {job_id}` again.
"""
    if s["stage"] == store.ANALYZED:
        a = json.loads((d / "analysis.json").read_text(encoding="utf-8"))
        choice = a["resume_choice"]
        ext = Path(choice).suffix.lower()
        if ext == ".docx":
            how = f"""The base resume is Word (.docx). Do NOT edit it. Run `uv run jobpilot resume dump "{choice}"` to see
its numbered paragraphs, then write {rel(d / 'resume_edits.json')}:
  {{"replace": {{"p12": "new text"}}, "insert_after": {{"p15": ["new bullet"]}}, "delete": ["p20"], "move_after": {{"p30": "p18"}}}}
(all keys optional; ids from the dump; inserted paragraphs copy the formatting of the anchor paragraph).
Never change the name/contact paragraphs."""
        elif ext == ".tex":
            how = f"""The base resume is LaTeX. Copy profile/resumes/{choice} to {rel(d / 'resume.tex')} and edit that copy.
Keep the preamble/layout; change content only. Never change the name/contact lines."""
        else:
            how = f"The chosen resume ({choice}) is a PDF and can't be edited: write resume_edits.json as {{}} and say so in changes.md."
        startup = a.get("flag") == "STARTUP"
        return head + f"""
## Step 2 - tailor  (then: uv run jobpilot complete {job_id} tailor)

Your analysis: {rel(d / 'analysis.json')}  (flag {a.get('flag')}, fit {a['fit']['score']}, resume {choice})

1. Resume. {how}
   Tailor for THIS JD: reorder/reword bullets to lead with the must-haves, swap in more relevant bullets
   from the knowledge base, sharpen the summary/skills line. Same facts, better emphasis. It must not get
   longer than the base resume (page count is checked).
2. {rel(d / 'changes.md')}: one bullet per change: what changed, why (JD requirement), and `source:` the KB file
   the fact came from. Every bullet needs a `source:`.
3. {rel(d / 'cover_letter.md')}: 180-350 words, addressed to the company, specific to the role and company
   (use your research), grounded in KB facts (stories.md is good material). Plain markdown, no placeholders
   like [Name] or brackets. Sign off with the person's name from the KB.
{f'''4. {rel(d / 'outreach_email.md')} (if no founder was found, address it to the company's hiring/careers contact): short personal email (90-160 words) to the founder(s) you found:
   first line `Subject: ...`, then the email. Why this company, one concrete relevant proof point, a clear ask.''' if startup else ''}
Then run the complete command. It renders the PDFs and checks them.
"""
    return head + f"\nNothing to do: job is at stage '{s['stage']}'."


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


def validate_analysis(s: dict) -> tuple[list[str], dict | None]:
    d = store.job_dir(s["id"])
    errs: list[str] = []
    a = _read_json(d / "analysis.json", errs)
    if a is None:
        return errs, None
    for k in ("jd", "company", "fit", "flag", "resume_choice", "next_steps"):
        if k not in a:
            errs.append(f"analysis.json: missing key '{k}'")
    if errs:
        return errs, a
    if a["flag"] not in FLAGS:
        errs.append(f"flag must be one of {FLAGS}")
    score = a["fit"].get("score")
    if not isinstance(score, (int, float)) or not 0 <= score <= 100:
        errs.append("fit.score must be a number 0-100")
    for k in ("role_summary", "must_have"):
        if not a["jd"].get(k):
            errs.append(f"jd.{k} is empty")
    if not a["company"].get("what_they_do"):
        errs.append("company.what_they_do is empty - research the company")
    names = [r["file"] for r in resume.base_resumes()]
    if a["flag"] != "SKIP" and a["resume_choice"] not in names:
        errs.append(f"resume_choice '{a['resume_choice']}' is not one of {names}")
    if config.normalize_company(s["company"]) in config.big_companies() and a["flag"] not in ("BIG_CO", "SKIP"):
        errs.append(f"{s['company']} is on the big-company list: flag must be BIG_CO")
    if a["flag"] == "STARTUP":
        f = a.get("founders") or []
        if not f and not (a.get("founders_note") or "").strip():
            errs.append("flag is STARTUP but founders is empty - find founders, or if you really can't, "
                        "set founders_note to where you searched (never change the flag to avoid this)")
        for x in f:
            if not x.get("name") or not x.get("source_url"):
                errs.append("each founder needs name and source_url")
            if x.get("email") and not x.get("email_source"):
                errs.append(f"founder {x.get('name')}: email given without email_source - only publicly listed emails")
    return errs, a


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
    j, c, f = a["jd"], a["company"], a["fit"]
    lines = [f"# {s['company']} - {s['title']}", "",
             f"**Flag:** {a['flag']} ({a.get('flag_reason', '')})  ", f"**Fit:** {f['score']}/100 - {f.get('verdict', '')}  ",
             f"**Location:** {j.get('location') or s.get('location')} ({j.get('work_mode', '')})  ",
             f"**Posting:** {s['url']}", "", "## Role", j.get("role_summary", ""), "",
             "**Must have:** " + "; ".join(j.get("must_have", [])), "",
             "**Nice to have:** " + "; ".join(j.get("nice_to_have", [])), "",
             "## Company", f"{c.get('what_they_do', '')}", "",
             f"Employees: {c.get('employees', '?')} · Stage: {c.get('stage', '?')} · Funding: {c.get('funding', '?')} · "
             f"Founded: {c.get('founded', '?')} · HQ: {c.get('hq', '?')} · {c.get('website', '')}", "",
             "## Fit", "**Strengths:**", *[f"- {x}" for x in f.get("strengths", [])], "**Gaps:**",
             *[f"- {x}" for x in f.get("gaps", [])], ""]
    if a.get("founders"):
        lines += ["## Founders / contacts", *[
            f"- {x['name']} ({x.get('title', '')}) {x.get('linkedin', '')} {('· ' + x['email'] + ' (source: ' + str(x.get('email_source')) + ')') if x.get('email') else ''}"
            for x in a["founders"]], ""]
    lines += ["## Next steps", *[f"- {x}" for x in a.get("next_steps", [])]]
    (store.job_dir(s["id"]) / "summary.md").write_text("\n".join(lines), encoding="utf-8")


def complete(job_id: str, step: str) -> tuple[bool, list[str]]:
    s = store.load(job_id)
    expected = {"analyze": store.NEW, "tailor": store.ANALYZED}.get(step)
    if expected is None:
        return False, [f"unknown step '{step}' (use analyze or tailor)"]
    if s["stage"] != expected:
        return False, [f"job is at stage '{s['stage']}', step '{step}' needs stage '{expected}'. "
                       f"Run `uv run jobpilot brief {job_id}` to see what to do next."]
    attempts = s.setdefault("attempts", {})
    if step == "analyze":
        errs, a = validate_analysis(s)
        if errs:
            return _failed(s, step, errs)
        render_summary(s, a)
        s.update(flag=a["flag"], fit=a["fit"]["score"], company_info=a["company"],
                 next_action="; ".join(a.get("next_steps", [])[:2]))
        if a["flag"] == "SKIP" or a["fit"]["score"] < config.preferences()["limits"]["min_fit_score"]:
            store.set_stage(s, store.LOW_FIT, f"fit {a['fit']['score']}, flag {a['flag']}: {a['fit'].get('verdict', '')}")
            return True, ["closed as low fit - nothing more to do for this job"]
        store.set_stage(s, store.ANALYZED, f"fit {a['fit']['score']}, flag {a['flag']}")
        return True, [f"analysis accepted - next: `uv run jobpilot brief {job_id}` for the tailor step"]
    a = json.loads((store.job_dir(job_id) / "analysis.json").read_text(encoding="utf-8"))
    errs = validate_and_render_tailoring(s, a)
    if errs:
        return _failed(s, step, errs)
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
        raise SystemExit(f"Not marked failed: job is already at '{s['stage']}' (only new/analyzed jobs can fail).")
    store.set_stage(s, store.NEEDS_ATTENTION, reason, error=reason)


def retry(job_id: str) -> None:
    """Put a needs_attention job back to the last agent stage it reached."""
    s = store.load(job_id)
    back = store.ANALYZED if (store.job_dir(job_id) / "summary.md").exists() else store.NEW
    s["attempts"] = {}
    store.set_stage(s, back, "retry requested")

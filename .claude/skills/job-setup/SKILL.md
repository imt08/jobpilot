---
name: job-setup
description: First-time setup and profile changes - installs requirements, imports the user's resumes, builds their knowledge base by reading the resumes and interviewing them, sets job preferences, writes their search plan (keywords + title filters) and picks job sources. Use for /job-setup, "set me up", "update my profile/preferences/sources", "add a resume", and on its own for "update my search plan / keywords" or "write my search plan".
---

# /job-setup - get a new user ready (assume they are not technical)

Talk in plain language, one small step at a time. Never ask them to open a terminal - you run everything.
Ask at most 3-4 questions per message. Skip steps that are already done (`uv run jobpilot doctor` shows them).

**Only the search plan?** If the user already finished setup and just wants their search plan written or
updated ("update my search plan", "change my keywords", or /job-find offered it), do ONLY step 5b - don't
re-interview them or redo anything else.

## 1. Install requirements
- Check `uv --version` (Windows fallback: `$env:USERPROFILE\.local\bin\uv.exe --version`).
- If uv is missing or `uv run jobpilot doctor` fails: tell them "I'll install the tools this needs (a Python
  manager, a PDF engine and a browser engine). It takes a few minutes." Then run:
  - Windows: `powershell -ExecutionPolicy Bypass -File setup.ps1`
    (add `-WithLibreOffice` if Microsoft Word isn't installed and they have .docx resumes;
     add `-WithLatex` if they have a .tex/LaTeX resume)
  - macOS/Linux: `bash setup.sh` (add `--with-latex` for LaTeX resumes)
- If uv was just installed, use the full path to uv for the rest of this session.

## 2. Sample data or their own?
Ask: "Do you want to try it first with a sample profile (fictional person), or set it up with your own resume?"
- Sample: `uv run jobpilot init-profile --sample --force`, then jump to step 7.
- Own: `uv run jobpilot init-profile`.

## 3. Resumes
- Ask them to drag their resume file(s) into the `profile/resumes` folder in the VS Code sidebar, or paste the
  file path(s) and you copy them there.
- Best formats: Word (.docx) or LaTeX (.tex) - these can be tailored. A PDF can only be sent as-is; if they only
  have a PDF, suggest exporting a .docx from wherever they made it (Google Docs/Word/Canva -> Download as .docx).
- More than one resume: ask which is their main one and what each is for. Write `profile/resumes/index.yaml`
  (file, rank, use_for keywords, notes).

## 4. Knowledge base (the most important step)
- Read every resume: `uv run jobpilot resume dump "<file>"` (works for .docx/.pdf/.tex).
- Fill `profile/knowledge_base/*.md` from them. Remove the `TODO` line from each file once it's filled.
- Then interview them for what a resume never has (a few questions at a time):
  about.md: current & expected CTC (LPA), notice period / buyout, relocation, work mode, work authorization.
  experience.md: for each role, achievements NOT on the resume, with numbers.
  stories.md: 3-5 stories (problem -> what they did -> result).
  answers.md: why they're looking, standard form answers, how to handle diversity questions.
  skills.md: level + where each skill was used (only real usage).
- Read it back as a short summary and ask "Anything wrong or missing?"

## 5. Preferences -> `profile/preferences.yaml`
Ask: what roles they're after (in their words - you turn it into keywords in 5b), cities (+ remote?), years
of experience, roles or titles they definitely don't want, companies to avoid, and how many good jobs they want per run (`good_jobs_per_run`, default 5: /job-find keeps
checking jobs until that many pass the fit check, up to 5x as many checks; more = more usage).
Ask whether to skip jobs that are clearly above or below their level even when the skills match
(`limits.close_on_seniority_mismatch`, default yes - say no if they want to see stretch roles too).

## 5b. Search plan -> `search.keywords`, `include_title_words`, `exclude_title_words`
Read `.claude/skills/job-setup/search-plan-guide.md` and follow it. Build the plan from the knowledge base
(skills.md, experience.md, about.md) plus their answers in step 5 - for their field, not tech defaults.
Show it (side by side with the current one if they have one), with one line of reasoning per list, and save
it only after they agree. Record `search.plan` as the guide says. This step is required - doctor reports
NOT READY until the plan has been reviewed.

## 6. Job sources -> `profile/sources.yaml`
Run `uv run jobpilot sources`, explain each in one line, and ask which to use. Defaults ON: company career
pages, Cutshort, YC startups. Sites marked `broken` don't work right now - leave them off. Opt-in with the caveat:
- LinkedIn: public listings only, no login used; LinkedIn's terms disallow scraping.
- Naukri: opens a visible browser window during searches; may need a one-time captcha.
Sites marked `planned` aren't built yet - offer `/job-add-source <site>`.
They can also add companies whose careers pages to watch ("add Postman's careers page").

## 7. Check and hand over
- `uv run jobpilot doctor` must end in READY; fix anything marked `--`.
- `uv run jobpilot estimate` - tell them the expected usage per run in one line.
- Finish with: "You're set. Type **/job-find** to find and prepare jobs, then **/job-review** to approve them."

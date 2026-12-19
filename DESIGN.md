# JobPilot - design

## Goals
- Find relevant jobs (India-focused), prepare a tailored resume and cover letter for each, and track everything.
- Flag **big companies** (the user applies manually) and **early-stage startups** (founder contacts plus an
  email draft).
- Never submit anything without the user's explicit approval for that job.
- Run inside Claude Code (VS Code extension first) on a Claude subscription: no API key.
- Usable by non-technical people: one setup command, plain-language interaction, a visual review page.

## Division of labour
| Concern | Owner | Why |
|---|---|---|
| Finding listings | **Code** (`jobpilot/sources/*`) | Deterministic and cheap. Uses no Claude usage. |
| Cheap filtering and dedupe | **Code** (`discover.py`) | Hundreds of listings are reduced to a short list before any AI reading. |
| Search plan (keywords, title filters) | **Claude, approved by the user** (`/job-setup` step 5b, `search-plan-guide.md`) | Written from the knowledge base for the person's field. After runs, code finds exclude-word candidates (`suggest.py`), Claude checks them against the profile and asks; nothing changes without a yes. |
| Saving the JD | **Code** | Agents read a saved copy: reproducible, and still there after the posting disappears. |
| Step order, retries, state | **Code** (`pipeline.py`, `store.py`) | Order is enforced by code, not by an agent's memory. |
| Validation of agent output | **Code** (`complete`) | Each step is refused until its output passes the checks. |
| Reading the JD, fit, company research, flag, tailoring, letters | **One agent per job** (`job-processor`, Sonnet, medium effort) | Fit is checked first from the JD alone; research and tailoring only happen for jobs that pass. Agents run in parallel, each with a clean context. |
| Company facts | **Company index** (`companies.py`) | Researched once per company, reused by every later job there. Shared layer in `config/company_index/`, local layer in `workspace/companies/`. |
| Coordination and progress messages | **Main chat** (`/job-find` skill, pinned to Sonnet, medium effort) | Runs in the VS Code panel; no CLI install needed. |
| Review and decisions | **User** on the local review page | A visual queue: approve, apply yourself, dismiss, edit. |

## Flow
```
/job-find
 ├─ doctor + estimate
 ├─ run-start --target N     N = good jobs wanted; check limit = N × max_checks_per_good_job
 ├─ discover:  sources → title/location/age/exclude filters → dedupe (seen.json) → fetch JD → job folder [new]
 │             queues up to (check limit − jobs already queued); leftovers from earlier runs go first
 ├─ loop: `next` → job-processor agents (in parallel). Code decides how many new jobs to start (enough to
 │        likely cover the good jobs still needed, at the recent pass rate) and stops at the target, the
 │        check limit, or an empty queue. Unchecked jobs stay queued [new] for the next run.
 │     1 fit check (JD + knowledge base, NO web) → fit.json → complete fit
 │           → code closes it if score < min_fit_score, wrong role, wrong location, or (setting) wrong seniority ──► [low_fit]
 │           → otherwise ──► [screened]; if the company index already has fresh, complete facts, code fills
 │             company.json itself ──► [analyzed]
 │     2 company (1-3 searches; founders for startups) → company.json → complete company
 │           → code saves it to the company index ──► [analyzed]
 │     3 tailor: pick resume (tailor.json) + resume edits + changes.md + cover letter (+ founder email) → complete tailor
 │           → code applies edits, renders PDFs, checks pages/contacts/sources/word count ──► [ready_for_review]
 │     a step failing 3× ──► [needs_attention]
 └─ run-end: digest + measured usage
/job-review  → approve | self_apply | dismiss ; edit cover letter ; notes, next step, date ; outcome tracking
/job-apply   → approved → applying → applied | needs_you
```

## Job folder (`workspace/jobs/<company>--<title>--<hash>/`)
`state.json`, `jd.md`, `fit.json`, `company.json`, `tailor.json`, `analysis.json` (merged by code from the three; the
review page reads it), `summary.md`, `resume_edits.json` + `resume.docx` (or `resume.tex`),
`resume.pdf`, `changes.md`, `cover_letter.md/.pdf`, `outreach_email.md` (startups), `log.md`.

## Resumes
- The user supplies them. `profile/resumes/index.yaml` gives the rank and what each resume is for. The agent
  picks one per job.
- **.docx**: the agent never edits Word XML. It reads a numbered paragraph dump and writes replace, insert,
  delete and move edits. Code applies them and keeps each paragraph's formatting.
- **.tex**: the agent edits a copy, and Tectonic compiles it.
- **Checks**: the tailored version can't be longer than the base resume; contact details must be unchanged;
  every change is listed in `changes.md` with the knowledge-base file it came from.

## Knowledge base (`profile/knowledge_base/`)
`about.md` (contact, CTC, notice period, relocation, work authorization), `experience.md` (every achievement,
with numbers), `projects.md`, `skills.md` (with evidence of where each was used), `education.md`, `stories.md`
(STAR stories for letters), `answers.md` (standard form answers). Built by `/job-setup` from the resumes plus an
interview.

## Sources (Nov 2026 status)
| Source | Method | Status |
|---|---|---|
| Company career boards (Greenhouse/Lever/Ashby) | official public JSON APIs | working, default on (18 Indian companies verified) |
| Instahyre | public JSON API | **broken** since Dec 2026 (API removed), off; needs a browser-based source |
| Cutshort | listing pages + schema.org JobPosting | working, default on |
| YC jobs (India) | public page data | working, default on |
| LinkedIn | logged-out guest pages | working, **opt-in** (terms of service) |
| Naukri | real browser (Playwright), persistent profile | built, **opt-in**, opens a window |
| Wellfound, Indeed, Foundit, hirist, iimjobs | n/a | planned. Plain requests are blocked; use `/job-add-source` |

Adding a source means one class (`search()` and optionally `fetch_jd()`), registered in the source registry
and in `config/sources.yaml`.

## Logging and progress
- `workspace/logs/run-<id>.jsonl`: structured events (source done or failed, stage changes, validation
  failures with errors).
- `workspace/jobs/<id>/log.md`: readable history for each job.
- `workspace/runs/<id>.json` and `<id>-digest.md`: run state and end-of-run summary.
- Progress shows in the chat (one line per batch), in `/job-status`, and live on the review page (5-second
  polling).

## Usage measurement
Claude Code logs every request with its token counts (`~/.claude/projects/<project>/…jsonl`, with subagents
in `subagents/`). `jobpilot usage` sums them and attributes each subagent to a job through the job id in its
task, and to a step (fit / company / tailor) through the job's stage history timestamps. Results are shown as an
API-equivalent cost using `config/pricing.yaml`. Subscription plans aren't
billed per token. `estimate` uses the average of the last runs (or starting assumptions before the first run).

## Phases
1. ✅ Setup flow, knowledge base, preferences, sources, review page
2. ✅ Sources: ATS boards, Cutshort, YC, LinkedIn (opt-in), Naukri (browser, opt-in); Instahyre broke in Dec 2026
3. ✅ Pipeline: state machine, validation, logging, digest, usage
4. ◐ Apply: assisted mode works; form filling requires browser-control tools (Claude in Chrome / Playwright
   MCP) and needs real-world testing per hiring system (Greenhouse, Lever and Ashby first).
5. ☐ Scheduled runs (optional; needs the Claude CLI or a cloud routine), follow-up reminders, Gmail drafts
   for founder emails.

## Releases and updates
- Work on a branch, test with a small `/job-find 5` in your own copy, open a PR, merge to `main`.
- To release: bump `version` in `pyproject.toml`, commit, tag `vX.Y.Z` on `main`, push the tag, and publish a GitHub
  release for it with short plain-language notes (users see them). Only releases reach users; `main` doesn't.
- `/jobpilot-update` → `jobpilot update` (`update.py`): reads the latest release from the public GitHub API, downloads
  its source zip, backs up every file it replaces or removes to `workspace/.cache/backup-*`, and installs the new
  files. `profile/`, `workspace/`, `.venv/`, `.tools/`, `.git/` and `.claude/settings.local.json` are never touched.
  Files the previous release installed (recorded in `workspace/.cache/installed_files.json`) and the new one
  dropped are removed. `--rollback` undoes the last update. A git checkout refuses to update (use `git pull`).
- `doctor` checks for a newer release at most once a day and points to `/jobpilot-update`. The repo must be public
  for this to work without any GitHub sign-in.
- Settings upgrades (`migrate.py`): when a release renames or reshapes a setting in `profile/`, a numbered
  migration edits the user's file line by line (values and comments kept, file backed up to
  `workspace/.cache/profile-backup-*`). `doctor` applies pending ones, so they run right after `/jobpilot-update`
  and at the start of every `/job-find`. Applied ids are recorded in `profile/.migrations.json`. Code keeps
  reading the old form too, so nothing breaks before the migration has run.


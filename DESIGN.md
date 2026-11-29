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
| Saving the JD | **Code** | Agents read a saved copy: reproducible, and still there after the posting disappears. |
| Step order, retries, state | **Code** (`pipeline.py`, `store.py`) | Order is enforced by code, not by an agent's memory. |
| Validation of agent output | **Code** (`complete`) | Each step is refused until its output passes the checks. |
| Reading the JD, company research, fit, flag, tailoring, letters | **One agent per job** (`job-processor`, Sonnet) | One pass by the agent that already read the JD. Agents run in parallel, each with a clean context. |
| Coordination and progress messages | **Main chat** (`/job-find` skill) | Runs in the VS Code panel; no CLI install needed. |
| Review and decisions | **User** on the local review page | A visual queue: approve, apply yourself, dismiss, edit. |

## Flow
```
/job-find
 ├─ doctor + estimate
 ├─ run-start
 ├─ discover:  sources → title/location/age/exclude filters → dedupe (seen.json) → fetch JD → job folder [new]
 ├─ loop: `next` → job-processor agents (N in parallel)
 │     brief → analysis.json → complete analyze ──► [analyzed]  or  [low_fit]
 │     brief → resume edits + changes.md + cover letter (+ founder email) → complete tailor
 │           → code applies edits, renders PDFs, checks pages/contacts/sources/word count ──► [ready_for_review]
 │     a step failing 3× ──► [needs_attention]
 └─ run-end: digest + measured usage
/job-review  → approve | self_apply | dismiss ; edit cover letter ; notes, next step, date ; outcome tracking
/job-apply   → approved → applying → applied | needs_you
```

## Job folder (`workspace/jobs/<company>--<title>--<hash>/`)
`state.json`, `jd.md`, `analysis.json`, `summary.md`, `resume_edits.json` + `resume.docx` (or `resume.tex`),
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
| Instahyre | public JSON API | working, default on |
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
task. Results are shown as an API-equivalent cost using `config/pricing.yaml`. Subscription plans aren't
billed per token. `estimate` uses the average of the last runs (or starting assumptions before the first run).

## Phases
1. ✅ Setup flow, knowledge base, preferences, sources, review page
2. ✅ Sources: ATS boards, Instahyre, Cutshort, YC, LinkedIn (opt-in), Naukri (browser, opt-in)
3. ✅ Pipeline: state machine, validation, logging, digest, usage
4. ◐ Apply: assisted mode works; form filling requires browser-control tools (Claude in Chrome / Playwright
   MCP) and needs real-world testing per hiring system (Greenhouse, Lever and Ashby first).
5. ☐ Scheduled runs (optional; needs the Claude CLI or a cloud routine), follow-up reminders, Gmail drafts
   for founder emails.

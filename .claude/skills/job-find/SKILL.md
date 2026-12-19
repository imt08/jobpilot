---
name: job-find
description: Find new jobs and prepare applications (optionally a job count, e.g. /job-find 20) - searches the enabled job sites, then one job agent per job checks the fit from the JD, and only for jobs that fit looks up the company, flags it (auto / big company / startup), tailors the resume and writes the cover letter. Use when the user says /job-find, "find jobs", "run the pipeline", or "continue the run".
model: sonnet
effort: medium
---

# /job-find - find jobs and prepare applications

You are the coordinator. Code (`uv run jobpilot ...`) owns order, state and validation; job agents do
the per-job thinking. Keep the user posted with one short line per phase. Never paste whole files.

If `uv` is not found, use the full path: Windows `$env:USERPROFILE\.local\bin\uv.exe`, mac/Linux `~/.local/bin/uv`.

## 0. How many jobs
If the user gave a number (`/job-find 20`), use it as N for this run only. Otherwise N is `max_new_jobs_per_run`
from profile/preferences.yaml (default 50). Pass it on: `estimate --jobs N` and `discover --limit N`.

## 1. Preflight
- `uv run jobpilot doctor`. If it ends with NOT READY, tell the user what's missing in plain words and
  suggest `/job-setup`. Stop.
  If it says a newer JobPilot version is available, mention it in one line ("A newer JobPilot is out - type
  /jobpilot-update after this run.") and carry on.
- `uv run jobpilot estimate --jobs N` and tell the user the estimate in one line
  (e.g. "This run: up to N jobs, roughly $X API-equivalent of usage - not billed on Pro/Max, but it counts toward your plan limit.").
  If the user's plan limit is a concern they can run fewer (`/job-find 20`) or lower `max_new_jobs_per_run`.
- Ask them to note their current session usage from Claude Code's `/usage` (e.g. "24% used") so we can
  measure what this run takes. Don't wait for an answer if they just want to go.

## 2. Start (or resume) the run
- `uv run jobpilot run-start`. If it says "Resuming unfinished run", skip discovery when `uv run jobpilot next`
  already lists pending jobs - just continue processing them.

## 3. Discovery
- `uv run jobpilot discover --limit N` (can take a few minutes; Naukri opens a browser window if enabled).
- Tell the user one line: how many found per source and how many new jobs were saved. Mention failed sources.
- If 0 new jobs were saved: say so, suggest widening keywords/locations in /job-setup, run `uv run jobpilot run-end`, stop.

## 4. Process jobs (the loop)
Read `max_parallel_agents` from profile/preferences.yaml (default 5).
1. `uv run jobpilot next` -> JSON list of pending jobs.
2. Launch one `job-processor` agent per job, up to max_parallel_agents at a time, in a single message.
   - description: `job <job_id>` (the job id MUST be in the description - usage tracking relies on it)
   - prompt: `Process job <job_id>. Start with: uv run jobpilot brief <job_id>`
3. When a batch finishes, run `uv run jobpilot status` and post one progress line, e.g.
   "Progress: 6/10 done - 2 ready for review (1 startup, 1 big company), 4 closed by the fit check."
4. Repeat from 1. A job that is still pending after its agent finished gets ONE more agent. If it is still
   pending after that, run `uv run jobpilot fail <job_id> "agent could not finish"` and move on.
Never do a job's fit check, research or tailoring yourself - always through a job-processor agent.
Keep your own context small: don't read job files or agent transcripts; the one-line agent results and
`status` are enough.

## 5. Finish
- `uv run jobpilot run-end` - prints the digest (also saved in workspace/runs/).
- Give the user a short summary: ready to review (by flag), startups with founder contacts, big companies,
  how many the fit check closed and the most common reasons, failures, and measured usage (per step). Ask them to check `/usage` again and tell you the new %, so the
  session cost per job is known (e.g. "50 jobs took 24% -> 70%: about 1% of a session per job").
  Then offer: "Type /job-review to open the review page."

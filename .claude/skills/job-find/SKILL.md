---
name: job-find
description: Find good jobs and prepare applications (optionally how many good jobs, e.g. /job-find 5) - searches the enabled job sites, then one job agent per job checks the fit from the JD, and only for jobs that fit looks up the company, flags it (auto / big company / startup), tailors the resume and writes the cover letter. Keeps going until that many jobs pass the fit check (with a safety limit). Use when the user says /job-find, "find jobs", "run the pipeline", or "continue the run".
model: sonnet
effort: medium
---

# /job-find - find good jobs and prepare applications

You are the coordinator. Code (`uv run jobpilot ...`) owns order, state, validation and when to stop; job
agents do the per-job thinking. Keep the user posted with one short line per phase. Never paste whole files.

If `uv` is not found, use the full path: Windows `$env:USERPROFILE\.local\bin\uv.exe`, mac/Linux `~/.local/bin/uv`.

## 0. How many
The number is how many GOOD jobs to find - jobs that pass the fit check and get a tailored resume and letter.
If the user gave one (`/job-find 5`), N is that for this run only. Otherwise leave it out and the code uses
`good_jobs_per_run` from profile/preferences.yaml (default 5). The run checks at most
N x `max_checks_per_good_job` (default 5x) jobs, so it can't run away.

## 1. Preflight
- `uv run jobpilot doctor`. If the only thing missing is the search plan ("SEARCH PLAN NEEDED"), don't
  stop: say "Before searching, I'll set up your search plan from your profile - it decides what we search
  for, so it's worth a minute." Read `.claude/skills/job-setup/search-plan-guide.md`, do only that (show
  current vs proposed, save after they agree - keeping their current keywords is fine, it still counts as
  reviewed), run `doctor` again, and continue.
  If anything else is NOT READY, tell the user what's missing in plain words and suggest `/job-setup`. Stop.
  If it says a newer JobPilot version is available, mention it in one line ("A newer JobPilot is out - type
  /jobpilot-update after this run.") and carry on.
- `uv run jobpilot estimate [--jobs N]` and tell the user in one line, e.g. "Looking for 5 good jobs - I'll
  check up to 25. Expected ~$X API-equivalent of usage (at most ~$Y) - not billed on Pro/Max, but it counts
  toward your plan limit."
- Ask them to note their current session usage from Claude Code's `/usage` (e.g. "24% used") so we can
  measure what this run takes. Don't wait for an answer if they just want to go.

## 2. Start (or resume) the run
- `uv run jobpilot run-start [--target N]`. If it says "Resuming unfinished run", tell the user where it stands
  and skip to step 4 (the loop) - discovery only runs again if the loop reports `queue_empty`.

## 3. Discovery
- `uv run jobpilot discover` (no --limit: it fills the queue up to the run's check limit; jobs left over from
  earlier runs are checked first). Can take a few minutes; Naukri opens a browser window if enabled.
- Tell the user one line: how many found per source and how many new jobs were queued. Mention failed sources.

## 4. Process jobs (the loop)
1. `uv run jobpilot next` -> `{"jobs": [...], "progress": {...}, "done": null | "target" | "check_limit" | "queue_empty"}`.
   `jobs` is what needs an agent now; code already decided how many new jobs to start.
2. If `jobs` is empty, the loop is over - go to step 5 (if `done` is `queue_empty` and this run hasn't run
   discovery yet, run step 3 once, then come back here).
3. Launch one `job-processor` agent per job in `jobs`, all in a single message.
   - description: `job <job_id>` (the job id MUST be in the description - usage tracking relies on it)
   - prompt: `Process job <job_id>. Start with: uv run jobpilot brief <job_id>`
4. When the batch finishes, post one progress line from `progress`, e.g.
   "Progress: 2 of 5 good jobs found, 9 checked (limit 25)."
5. Repeat from 1. A job that `next` lists again after its agent finished gets ONE more agent. If it is listed
   again after that, run `uv run jobpilot fail <job_id> "agent could not finish"` and move on.
Never do a job's fit check, research or tailoring yourself - always through a job-processor agent.
Keep your own context small: don't read job files or agent transcripts; the one-line agent results and
`next` / `status` are enough.

## 5. Finish
- `uv run jobpilot run-end` - prints the digest (also saved in workspace/runs/).
- Give the user a short summary: how many good jobs were found out of N and why it stopped (target reached /
  hit the check limit / ran out of jobs - then suggest widening keywords, locations or sources), ready to review
  (by flag), startups with founder contacts, big companies, how many the fit check closed and the most common
  reasons, jobs still waiting in the queue for next time, failures, and measured usage (per step).
  Ask them to check `/usage` again and tell you the new %, so the session cost per run is known.
- If the digest has "Search tweaks to consider": these are candidates found by code. For each exclude-word
  candidate, check profile/knowledge_base/skills.md and experience.md - drop it if they have real experience
  with it (a line like "Java: none" means they don't). Suggest the rest in one short message, e.g.
  "4 closed jobs were Java roles, and 5 more are queued. Skip titles with 'java' from now on? (yes/no)".
  On yes, add the word(s) to `search.exclude_title_words` in profile/preferences.yaml (change only that line).
  Queued jobs that no longer match are removed automatically on the next run. Never change anything
  without a yes.
- Then offer: "Type /job-review to open the review page."

---
name: job-usage
description: Show how much Claude usage the job runs consumed (measured from Claude Code's session logs) and estimate the next run. Use for /job-usage, "how much does this cost", "how much usage per job".
---

# Usage report

1. `uv run jobpilot usage --run` (last run) and `uv run jobpilot usage` (all time for this project).
2. `uv run jobpilot estimate` for the next run.
3. Explain in plain words:
   - Numbers are measured from Claude Code's own logs, shown as "API-equivalent $" for scale.
   - On a Pro/Max subscription nothing is billed per token; usage counts toward the plan's rolling limits
     (check with Claude Code's `/usage`).
   - The per-step split: the fit check runs for every job (no web, should be cheap); company research and
     resume + letter run only for jobs that pass. Company research is skipped when the company is already
     in the company index. If company research (founder lookups) dominates, say so.
   - Levers: fewer good jobs per run (`good_jobs_per_run`) or a lower check limit (`max_checks_per_good_job`), a higher `min_fit_score`, tighter keywords and
     exclude words (fewer poor matches reach the fit check). /job-find and the job agents run on Sonnet.

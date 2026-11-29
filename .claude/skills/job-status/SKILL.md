---
name: job-status
description: Show where every job application stands - counts per stage, what needs the user, upcoming next steps, last run digest. Use for /job-status, "where are my applications", "what's pending".
---

# /job-status

1. `uv run jobpilot status`
2. Read the newest `workspace/runs/*-digest.md` if there is one.
3. Answer in a few lines: how many jobs are waiting for review, approved (waiting for /job-apply), applied,
   interviews; anything in needs_attention (with the reason, and offer `uv run jobpilot retry <id>`);
   the next 3 follow-ups with dates. Suggest `/job-review` to act on them.

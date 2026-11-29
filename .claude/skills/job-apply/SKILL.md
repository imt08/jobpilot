---
name: job-apply
description: Submit the applications the user approved on the review page. Uses browser-control tools when available to fill and submit forms; otherwise walks the user through it. Use for /job-apply, "submit my approved applications".
---

# /job-apply - submit approved applications

Only jobs the user approved on the review page are touched. Never apply to anything else.

1. `uv run jobpilot apply-queue` -> approved jobs (id, company, apply_url, folder). If empty, tell the user
   to approve jobs in /job-review first. Stop.
2. Tell the user how many will be submitted and go one job at a time:
   `uv run jobpilot set-stage <id> applying`.

## A. If you have browser-control tools (Claude in Chrome `mcp__claude-in-chrome__*`, or Playwright `mcp__playwright__*`)
For each job:
- Open `apply_url`. Fill the form ONLY from: profile/knowledge_base/about.md and answers.md, the job's
  `cover_letter.md`, and upload the job folder's `resume.pdf` (and `cover_letter.pdf` if there is a field).
- Questions the KB can't answer truthfully, a captcha, a login/sign-up wall, an assessment, or anything
  asking for passwords or payment -> do NOT guess. Run
  `uv run jobpilot set-stage <id> needs_you --note "<what is needed>"` and move on.
- Submit, then save what the confirmation page said to `<folder>/applied.md` and run
  `uv run jobpilot set-stage <id> applied --note "submitted by Claude"`.

## B. Without browser-control tools (assisted mode)
For each job: open the apply link for them (Windows `start "" "<url>"`, macOS `open "<url>"`), tell them which
files to upload (full paths to resume.pdf / cover_letter.pdf) and paste the answers they'll need (from
answers.md / about.md, adapted to this company). When they say it's submitted:
`uv run jobpilot set-stage <id> applied --note "submitted by user"`.
Mention once that installing Claude in Chrome lets Claude fill these forms itself.

3. Finish with a short list: applied / needs you (with the reason) and suggest `/job-review` to see them.

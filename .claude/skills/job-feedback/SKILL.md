---
name: job-feedback
description: Report a problem, request a feature, or give feedback about JobPilot. Claude writes it up and opens a pre-filled GitHub issue for the user to submit. Use for /job-feedback, "report a bug", "this is broken", "I have an idea", "send feedback".
---

# /job-feedback - file a bug, idea or feedback

The user may not be technical. Let them describe it in their own words; you do the writing.

1. Ask what happened or what they'd like (skip if they already said). Work out the kind:
   **bug** (something broke), **idea** (feature, new job site, change), or **feedback** (general impressions).
2. For a bug, gather useful context yourself instead of asking them:
   - which command, what they expected, the error text (from this conversation, or the last lines of the
     newest `workspace/logs/run-*.jsonl`, or the job's `log.md`)
   - OS (Windows/Mac/Linux) and the version from `pyproject.toml`
   - `uv run jobpilot doctor` output if setup-related
3. **Privacy - strict:** the issue is visible to everyone with access to the repo. Never include anything from
   `profile/` (resume text, name, email, phone, CTC, employers) or job-specific personal content (cover letters,
   resume edits). Company names and job titles are fine. Replace personal values with `[removed]`.
4. Write a short title and a clear body (what happened, expected, steps, error, environment).
   Show it to the user and ask "Send this?". Edit until they're happy.
5. File it:
   - If `gh` is installed and logged in (`gh auth status` succeeds) and the user agrees:
     `gh issue create --repo <repo> --title "<title>" --body-file <tmp file> --label <bug|enhancement|feedback>`
     (if the label doesn't exist, retry without `--label`). Give them the issue link.
   - Otherwise open a pre-filled new-issue page in their browser for them to review and submit
     (they must be signed in to GitHub):
     `<repo_url>/issues/new?title=<url-encoded title>&body=<url-encoded body>&labels=<label>`
     Windows: `start "" "<url>"`; macOS: `open "<url>"`. Keep the body under ~6000 characters.
   `repo_url` is in `config/project.yaml`. If it still says YOUR-USERNAME, tell the user to ask whoever shared
   JobPilot for the repo link, or to post in the repo's Issues tab.
6. Thank them in one line.

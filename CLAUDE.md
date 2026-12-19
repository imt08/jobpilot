# JobPilot - instructions for Claude

This project helps a (usually non-technical) person find jobs in India and prepare tailored applications,
run entirely from Claude Code (VS Code extension or terminal) on their Claude subscription - no API key.

## How it is organized
- `jobpilot/` Python package; the CLI is `uv run jobpilot <command>` (if `uv` isn't on PATH, use
  `~/.local/bin/uv` or `%USERPROFILE%\.local\bin\uv.exe`). Code owns ordering, state and validation.
- `.claude/skills/` the user-facing commands: /job-setup, /job-find, /job-review, /job-apply, /job-status, /job-usage, /job-add-source, /job-feedback, /jobpilot-update.
- `.claude/agents/job-processor.md` the per-job agent used by /job-find (one agent per job, runs on Sonnet).
- `config/` shipped defaults (sources, company career boards, big-company list, pricing).
- `profile/` the user's resumes, knowledge base, preferences, source choices. PRIVATE, git-ignored.
- `workspace/` jobs, run logs, digests. PRIVATE, git-ignored.

## Rules
- Never commit or share anything in `profile/` or `workspace/`. Never send the user's personal data anywhere
  except the application forms the user approved.
- Facts about the user come only from `profile/`. Never invent experience, numbers or skills.
- Renaming or reshaping a setting in `profile/`: keep reading the old form in code, and add a migration in
  `jobpilot/migrate.py` (doctor applies it to every user's profile). Never make users edit settings by hand.
- Job state only moves through `uv run jobpilot complete|fail|retry|set-stage` - never edit state.json by hand.
- Nothing is submitted to an employer unless the user approved that job on the review page.
- Talk to the user in plain language; they may not be technical. Don't show raw JSON unless asked.
- Job commands start with `job-`; commands that maintain JobPilot itself start with `jobpilot-`. Both prefixes keep
  them from clashing with Claude Code's built-in commands; keep it that way for new ones.
- Work on a branch, test, merge to main, then release by tagging (see "Releases" in DESIGN.md). Users only get tagged
  releases through /jobpilot-update, so bump `version` in pyproject.toml to match the tag.
- See DESIGN.md for the architecture.

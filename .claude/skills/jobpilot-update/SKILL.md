---
name: jobpilot-update
description: Update JobPilot itself to the latest released version (never touches the user's profile, resumes or jobs), or undo the last update. Use for /jobpilot-update, "update jobpilot", "is there a new version", "get the latest version", "undo the update".
---

# /jobpilot-update - get the latest JobPilot

If `uv` is not found, use the full path: Windows `$env:USERPROFILE\.local\bin\uv.exe`, mac/Linux `~/.local/bin/uv`.

## Undo
If the user wants to undo the last update: `uv run jobpilot update --rollback`, then `uv run jobpilot doctor`,
and tell them in one line that the previous version is back. Stop.

## Update
1. `uv run jobpilot update --check`.
   - Already the latest: tell them in one line. Stop.
   - Couldn't check: say why in plain words (no internet, or no release published yet). Stop.
   - Newer version: tell them the version and summarize "What's new" in plain language (a few bullets).
     Ask if they want to update now, unless they already said so.
2. If a job run is in progress (`uv run jobpilot status` shows jobs still being prepared), suggest finishing it
   first with /job-find - the new version may change how jobs are processed. Update anyway if they want.
3. `uv run jobpilot update`.
   - "git checkout": this is a developer copy - tell them to update it with git (`git pull`), and stop.
   - Any other error: explain it plainly; nothing was changed.
4. `uv run jobpilot doctor` - this also installs any new libraries the update needs. Fix anything marked `--`
   (or suggest /job-setup). If it says SEARCH PLAN NEEDED (new in this version), explain in one line that
   JobPilot now writes the search keywords from their profile, then do it: read
   `.claude/skills/job-setup/search-plan-guide.md` and follow it (they approve before anything is saved).
5. Tell them: updated from X to Y, their profile, resumes and jobs were not touched, and if anything seems
   wrong they can type /jobpilot-update and ask to undo it.
   If the notes mention new settings or new commands, mention them in one line each.

Never edit files by hand during an update - the `update` command does it all and keeps a backup.

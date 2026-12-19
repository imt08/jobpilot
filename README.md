# JobPilot

Finds jobs in India, tailors your resume and cover letter for each one, and keeps everything in one review
page. It runs inside **Claude Code in VS Code** on your Claude subscription. You don't need an API key or a
terminal.

- Searches company career pages, Cutshort and YC startups (LinkedIn and Naukri are optional), using a search
  plan Claude writes from your profile and you approve.
- Checks each job against your profile first. Only the ones that fit get company research and a tailored
  resume and cover letter. It only uses facts you gave it.
- **Big companies** are flagged for you to apply yourself. **Early-stage startups** come with founder
  contacts and a draft email.
- Nothing is submitted until you approve it on the review page.

## What you need
1. **VS Code**: https://code.visualstudio.com
2. **Claude Code extension** for VS Code (search "Claude Code" in the Extensions panel) and a **Claude Pro or
   Max** plan.
3. Your resume, ideally as **Word (.docx)** or **LaTeX (.tex)**. A PDF works but can't be tailored.

## Get started (about 15 minutes)
1. Download the latest version from this repo's **Releases** page (on the right): under **Assets**, pick
   **Source code (zip)**, then unzip it.
2. In VS Code: **File → Open Folder…** and pick the unzipped folder.
3. Open the Claude Code panel and type **`/job-setup`**. Claude installs what's needed, reads your resume and asks
   you a few questions to build your profile.
4. Type **`/job-find 3`** to find jobs and prepare applications. The number is how many **good** jobs you want:
   Claude keeps checking jobs until that many fit you (checking at most 5x as many), then tailors a resume and
   cover letter for each. Plain `/job-find` looks for 5.
5. Type **`/job-review`** to go through them. Approve, apply yourself, or dismiss each one.
6. Type **`/job-apply`** to submit the ones you approved.

## Commands
All JobPilot commands start with `/job`. Type `/job` in the Claude Code panel to see them all.

| Type | What it does |
|---|---|
| `/job-setup` | First-time setup, or update your resumes, profile, preferences and job sites |
| `/job-find` or `/job-find 3` | Find good jobs and prepare resumes and cover letters (the number = how many good jobs you want; default 5) |
| `/job-review` | Open the review page |
| `/job-apply` | Submit the applications you approved |
| `/job-status` | Where everything stands, and upcoming follow-ups |
| `/job-usage` | How much Claude usage the runs took, and an estimate for the next one |
| `/job-add-source` | Add a job site, or a company's careers page |
| `/job-feedback` | Report a problem or suggest an idea. Claude writes it up and files it for you |
| `/jobpilot-update` | Get the latest version of JobPilot (your profile and jobs are kept) |

## Usage and cost
On Pro or Max you are **not charged per job**. Runs count toward your plan's usage limits. Each job takes
about the same work as a long chat, and `/job-find` shows an estimate before it starts. `/job-usage` shows what
runs actually used, measured from Claude Code's own logs. To use less, lower `good_jobs_per_run` in
`profile/preferences.yaml` or raise `min_fit_score`.

## Your data
Your resumes, profile and job history stay in the `profile/` and `workspace/` folders on your computer and
are never uploaded to this project. Nobody else using JobPilot can see them, including whoever shared it with
you. Claude reads them to do the work, the same way it reads anything you share in a chat.

## Using job sites responsibly
JobPilot reads public job listings at a slow, polite pace and backs off when a site asks it to. LinkedIn and
Naukri are off by default because their terms don't allow automated access; turn them on only if you accept
that. Applications are only ever submitted for jobs you approved, with information from your own profile.

## Good to know
- **First run:** use `/job-find 3`. Check your usage with Claude Code's `/usage` before and after, so you know
  what a run costs you.
- **Big companies** are never applied to automatically. You get a tailored resume and cover letter to use
  yourself (a referral helps a lot).
- **Startups** come with founder contacts and an email draft. Send it from your own email.
- **Mac:** if your resume is a Word file and you don't have Microsoft Word, install the free
  [LibreOffice](https://www.libreoffice.org/download/). `/job-setup` will tell you if it's needed.
- **Stuck?** Ask Claude in the panel in plain words, e.g. "why didn't it find any jobs?".

## Getting a newer version
Type **`/jobpilot-update`**. Claude tells you what's new and updates JobPilot in place. Your resumes, profile and
jobs are never touched, and it keeps a backup so you can say "undo the update" if something seems off.
When a new version is out, `/job-find` mentions it at the start.

On a version from before `/jobpilot-update` existed, update once by hand: download the latest release, unzip it to a
new folder, copy your `profile` and `workspace` folders into it, open the new folder in VS Code and type
`/job-setup`.

## Feedback, problems and ideas
Type **`/job-feedback`** in Claude Code and describe it in your own words. Claude writes it up and opens it on
GitHub for you to submit. It never includes your resume or personal details.

You can also post directly in the repo's **Issues** tab: **New issue**, then pick *Something's broken*,
*Idea or request*, or *General feedback*.

## License
Copyright (C) 2026 Mahendra. JobPilot is free software: you can use, share and change it under the terms of
the [GNU General Public License v3](LICENSE) or (at your option) any later version. If you share a changed
version, it must be under the same license, with its source code available.


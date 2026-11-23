# JobPilot

Finds jobs in India, tailors your resume and cover letter for each one, and keeps everything in one review
page. It runs inside **Claude Code in VS Code** on your Claude subscription. You don't need an API key or a
terminal.

- Searches company career pages, Instahyre, Cutshort and YC startups (LinkedIn and Naukri are optional).
- For every matching job it summarizes the role, researches the company, scores your fit, and makes a
  tailored resume and cover letter. It only uses facts you gave it.
- **Big companies** are flagged for you to apply yourself. **Early-stage startups** come with founder
  contacts and a draft email.
- Nothing is submitted until you approve it on the review page.

## What you need
1. **VS Code**: https://code.visualstudio.com
2. **Claude Code extension** for VS Code (search "Claude Code" in the Extensions panel) and a **Claude Pro or
   Max** plan.
3. Your resume, ideally as **Word (.docx)** or **LaTeX (.tex)**. A PDF works but can't be tailored.

## Get started (about 15 minutes)
1. Download this project (green **Code** button → **Download ZIP**) and unzip it.
2. In VS Code: **File → Open Folder…** and pick the unzipped folder.
3. Open the Claude Code panel and type **`/setup`**. Claude installs what's needed, reads your resume and asks
   you a few questions to build your profile.
4. Type **`/run`** to find jobs and prepare applications.
5. Type **`/review`** to go through them. Approve, apply yourself, or dismiss each one.
6. Type **`/apply`** to submit the ones you approved.

## Commands
| Type | What it does |
|---|---|
| `/setup` | First-time setup, or update your resumes, profile, preferences and job sites |
| `/run` | Find new jobs and prepare resumes and cover letters |
| `/review` | Open the review page |
| `/apply` | Submit the applications you approved |
| `/status` | Where everything stands, and upcoming follow-ups |
| `/usage-report` | How much Claude usage the runs took, and an estimate for the next one |
| `/add-source` | Add a job site, or a company's careers page |

## Usage and cost
On Pro or Max you are **not charged per job**. Runs count toward your plan's usage limits. Each job takes
about the same work as a long chat, and `/run` shows an estimate before it starts. `/usage-report` shows what
runs actually used, measured from Claude Code's own logs. To use less, lower `max_new_jobs_per_run` in
`profile/preferences.yaml` or raise `min_fit_score`.

## Your data
Your resumes, profile and job history stay in the `profile/` and `workspace/` folders on your computer and
are never uploaded to this project. Claude reads them to do the work, the same way it reads anything you
share in a chat.

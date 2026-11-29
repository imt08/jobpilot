---
name: job-review
description: Open the review page in the browser, where the user approves applications, chooses to apply themselves, edits cover letters, sees founder contacts and tracks outcomes. Use for /job-review, "show my jobs", "open the tracker".
---

# /job-review - open the review page

1. Start the local review server in the background (it keeps running):
   `uv run jobpilot review` with run_in_background. It opens http://127.0.0.1:8765 in the browser.
   If it fails because the port is in use, the page is already running - just tell the user the address.
2. Tell the user, briefly:
   - **To review**: each job shows the summary, fit, the tailored resume + cover letter and what was changed.
     Buttons: *Approve - Claude applies*, *I'll apply myself*, *Dismiss*.
   - **Big companies** only offer *I'll apply myself* (resume is ready to use).
   - **Startups** show founder contacts and an email draft to copy.
   - Cover letters can be edited right on the page; the PDF updates when saved.
   - Approved jobs get submitted when they run `/job-apply`.
   - "Export to Excel (CSV)" downloads the whole tracker.
3. They can also double-click `open-review.bat` (Windows) later without Claude.

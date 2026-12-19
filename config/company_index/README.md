# Shared company index

One JSON file per company: public facts (what they do, size, stage, funding, founders with the public
source of each contact) so a run doesn't research the same company again. Shipped with every release.

- Each user's own runs save to `workspace/companies/` (private, never overwritten by an update).
- A lookup uses whichever of the two was checked more recently; entries older than
  `limits.company_info_max_age_days` (default 90) are re-checked.
- Maintainer: `uv run jobpilot companies share [names...]` copies local entries here for the next release.
  Review them before committing - only public company facts belong here, never anything about a user.

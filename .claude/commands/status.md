---
description: Daily brief - pipeline by stage, what needs Max today, budget vs cap, earnings this week
---
Run `python3 scripts/report.py status` (it writes `reports/status_<date>.md`). Then check:
- `inbox/` for unprocessed files (`python3 scripts/ingest.py list`). If any, suggest `/scout` or `/log-earnings`.
- Pending ledger rows older than 2 days, and REVISION_REQUESTED ads.
Reply to Max in **≤12 lines**: what needs Max today first (as a numbered list of actions), then pipeline, budget and earnings. No preamble.

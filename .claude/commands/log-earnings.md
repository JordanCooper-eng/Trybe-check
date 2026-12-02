---
description: Parse an earnings screenshot or CSV from inbox/ into data/earnings.csv
---
Delegate to **business-manager**: read earnings screenshots/CSVs in `inbox/`, log each payout line with
`python3 scripts/report.py add-earning --date ... --payer ... --brand ... --amount ... --ad-id ... --type ... --program-type ...`,
mark files done. Then advance any ad with first earnings to EARNING. Show Max a 3-line summary (new earnings, week total, all-time).

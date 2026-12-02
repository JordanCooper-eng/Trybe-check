---
description: Regenerate only the shots affected by brand feedback, using gen_log.csv
argument-hint: "<ad-id> \"<feedback>\""
---
Args: $ARGUMENTS
1. Map the feedback to shot ids and the cheapest change (edit-only: text, captions, trim, re-voice; or regenerate specific shots).
2. Delegate to **budget-controller** for a revision estimate. If the ad's total would exceed $25, **STOP and ask Max**.
3. Advance → GENERATING (from REVISION_REQUESTED). Delegate to **video-producer**: regenerate only the affected shots from
   gen_log.csv, `edit.py --version N+1`. Then run `/qa`. Increment `revision_count`.

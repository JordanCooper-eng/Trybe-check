---
description: Storyboard (if over threshold) -> draft -> final shots -> voice and lip-sync -> edit -> exports
argument-hint: "<ad-id> [--simulate]"
---
Ad: $ARGUMENTS
Preconditions: status MAX_APPROVED_PLAN or later (the guard enforces this). Delegate to **video-producer**.
- If `storyboard_required=yes` and not yet approved: stills → `scripts/storyboard.py` → advance to STORYBOARDED → show Max the
  contact sheet → **STOP**. On Max's yes, set `storyboard_approved=yes` in submissions.csv (orchestrator only), then continue.
- Advance → GENERATING. The producer generates (draft → final → voice/lip-sync), settling each ledger row and logging gen_log.csv.
- `--simulate` (dry run): no Runway calls at all. Use placeholder storyboard (`storyboard.py --placeholder`), colour bars,
  espeak-ng test voice: `python3 scripts/edit.py <ad-dir> --simulate`.
- After export → EDITED. Report: files, credits used vs estimate, takes per keeper, then suggest `/qa <ad-id>`.

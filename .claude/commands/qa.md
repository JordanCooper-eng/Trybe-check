---
description: Run compliance-qa on an ad's exports and write qa.md (PASS/FAIL with cheapest fixes)
argument-hint: "<ad-id>"
---
Ad: $ARGUMENTS. Delegate to **compliance-qa** for every file in `final/`.
- PASS → advance to QA_PASSED, then show Max the finals (paths + contact sheet) for final approval. **STOP**.
  On Max's yes: `pipeline.py advance <ad> MAX_APPROVED_FINAL --max-confirmed`, then suggest `/packet`.
- FAIL → increment `qa_fail_count`; route fixes (script → creative-director; shots → video-producer) using the cheapest fix listed.
  On the **second FAIL**, escalate to Max with the qa.md summary instead of auto-fixing.

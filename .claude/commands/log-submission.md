---
description: Log that Max uploaded an ad (or a brand decision) and update its status
argument-hint: "<ad-id> [submitted|approved|rejected|revision \"feedback\"]"
---
Args: $ARGUMENTS
- "submitted" (default): **only if Max says he uploaded it** → `pipeline.py advance <ad> SUBMITTED --max-confirmed`.
- approved / rejected / revision: delegate to **business-manager** to record decision, feedback, `rejection_reason` and
  `rejected_for_ai` (also parse any screenshot in `inbox/`). Then advance to APPROVED / REJECTED / REVISION_REQUESTED. For a
  revision, have business-manager draft the reply and suggest `/revise <ad-id> "<feedback>"`.

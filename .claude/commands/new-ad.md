---
description: Brief -> concepts and hooks -> casting -> shot plan -> cost estimate. Stops for Max's approval.
argument-hint: "<brand> [opp-id]"
---
Brand/opportunity: $ARGUMENTS
1. Check the opportunity is at BRIEFED with `ai_ok=yes` and `assets/<brand>/brief.yaml` exists. If not, stop and say what's missing.
2. Create the ad: `python3 scripts/pipeline.py new-ad --ad-id <brand>-<NNN> --opp-id <opp> --brand <brand> --concept c1 --format <format>`.
3. Delegate to **creative-director** → `creative.md` + `shot_plan.yaml`. If it requests a new character → `/cast` flow (Max gate).
4. Delegate to **compliance-qa** for a **script pre-check**: run `qa_lint.py` on the plan only. Fix any FAIL before showing Max.
5. Delegate to **budget-controller** → `scripts/estimate.py <ad-dir>/shot_plan.yaml --update-submission`.
6. Advance SCRIPTED → CAST → ESTIMATED.
7. Show Max: recommended concept, 3 hooks, script, shot list (type, duration, model), estimate (credits, $, caps, storyboard yes/no,
   provisional pricing note). **STOP.** Only on Max's explicit yes: `pipeline.py advance <ad> MAX_APPROVED_PLAN --max-confirmed`.

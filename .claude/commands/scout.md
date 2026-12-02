---
description: Ingest inbox/, run the AI-acceptance check, research and score opportunities, present a ranked shortlist
---
Delegate to **business-manager**: intake everything in `inbox/` → `data/opportunities.csv`; research each new brand;
run the **AI-acceptance check first** (ai_ok yes/no/pending, with the source quoted); draft AI-check messages for pending
brands; run `python3 scripts/score.py`; return the ranked shortlist with a one-line rationale each.

Then you (orchestrator) advance stages: new rows → AI_CHECK; ai_ok=no → RETIRED; scored rows with ai_ok yes or pending → SHORTLISTED.
Present the shortlist as a table (rank, brand, payout, score, ai_ok, rationale) plus the messages Max must send.
**STOP: Max picks which to pursue.** Only after Max names them: `pipeline.py advance <opp> MAX_SELECTED --max-confirmed`.

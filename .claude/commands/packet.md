---
description: Build the upload packet for an approved ad
argument-hint: "<ad-id>"
---
Ad: $ARGUMENTS. Requires status MAX_APPROVED_FINAL. Delegate to **business-manager** → `deliverables/<brand>/<ad-id>/packet.md`
(files, brief requirements met, primary text with AI disclosure, notes to brand incl. "all people are AI-generated characters;
please enable Meta's AI label", AI elements used, pre-upload checklist). Then re-run `python3 scripts/qa_lint.py <ad-dir>`
(it checks the packet caption and the AI elements note). If it passes → advance to UPLOAD_READY and tell Max:
"Upload in the Trybe app, then run /log-submission <ad-id>."

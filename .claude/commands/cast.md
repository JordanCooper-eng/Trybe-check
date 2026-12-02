---
description: Create or update AI characters (roster, bibles, refs, voices) and show reference sheets for approval
argument-hint: "[character-id | 'starter' | casting request]"
---
Delegate to **casting-director** with: $ARGUMENTS (empty or "starter" = propose the 4–6 character starter roster).
Gate 1: show Max the proposed character table (persona, look, style, voice description, categories). **STOP for approval.**
After approval, casting-director creates `cast/<id>/`, generates refs (or placeholders in a dry run) and the voice, and runs
the resemblance self-check. Gate 2: show Max the ref sheets (file paths and images). **STOP**. On approval, set the roster status to `approved`.

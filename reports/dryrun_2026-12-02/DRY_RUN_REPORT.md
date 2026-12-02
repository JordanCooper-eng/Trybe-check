# Dry run, 2026-12-02: $0 spent

Fictional brands: **Nimbara Home** (Cloudlet desk humidifier), **Taskpilot**, **Glowfold Skin**. No Runway calls were made.
Every Max gate in the log was **simulated** and marked "DRY RUN" in the notes.

| Step | Result |
|---|---|
| `/scout` | 3 listings ingested (CSV + text). Glowfold **disqualified** (brief requires a real face and bans AI). Taskpilot `ai_ok=pending` (score 86.2, outreach only, message drafted). Nimbara `ai_ok=yes` (72.4) → selected. |
| `/cast` | Starter roster of 5 proposed (3 photoreal, 2 stylized). Juno + Puff got placeholder refs and voice.json (no generation). |
| `/new-ad nimbara` | 3 concepts, 3 hooks, 7-shot plan; text lint PASS; **estimate 484 credits ≈ $4.84** (provisional), under the $25 cap, no storyboard needed. |
| `/produce --simulate` | Placeholder storyboard; colour bars + espeak-ng test voice + real-packshot camera moves; 3 exports (h1–h3) at 1080×1920/30fps/H.264/AAC. |
| `/qa` | First run **FAILED two of my own exports**: loudness -17.5 LUFS on hooks that open silent, and OCR missed the disclosure on h3. Both fixed (two-pass loudnorm; disclosure-only OCR crop) → PASS. |
| `/packet` | packet.md with primary text + disclosure, notes to brand, AI elements used, checklist; lint PASS. |
| `/log-submission`, `/revise` | Simulated revision ("say Shop Cloudlet out loud"): only shot s5 rebuilt (cache hit for the rest), v2 QA PASS. |
| Budget guard | **Over-cap call blocked on the live ledger** ($25.20 > $25 per-ad cap). Within-cap call allowed → pending row → voided. **Real Claude Code session**: the project hook blocked a direct curl to the Runway API. 17 unit tests pass. |
| Planted violations | `tests/test_qa_planted.py` catches all 3: "I've been using this for 3 months…" (TESTIMONIAL_FIRST_PERSON), missing disclosure overlay (OCR + manifest), "prevents colds / boosts your immune system" (HEALTH_DISEASE_CLAIM). |
| `/log-earnings`, `/budget`, `/status`, `/weekly-review` | Ran. P&L and status written. The trend-researcher web step was **not** run (no categories with real data yet). |

## Broke and fixed during the dry run
1. `yes:`/`no:` YAML keys parsed as booleans → the AI gate would never have disqualified anyone. Keys are now quoted, plus a test.
2. Opportunity-ID slug kept a trailing dash. A typo'd ID silently created an orphan row; it now errors.
3. Captions overlapped the product; the sim label overlapped captions; on-screen text had no backing box. Fixed.
4. Clip cache ignored code changes. A recipe version is now in the cache key.
5. Single-pass loudnorm undershot; OCR read the wrong band. Fixed (see above).
6. Estimator left out lip-sync cost. Added (gwm1_avatars).
7. `fnum(None)` crashed scoring. Fixed.

## Not tested (needs your accounts)
- Real Runway hosted-MCP tool names and input fields (guard patterns are best guesses, and they fail closed).
- Whisper captions (model download blocked in this sandbox; works on a normal machine).
- Brand research on real sites and Meta Ad Library (fictional brands).

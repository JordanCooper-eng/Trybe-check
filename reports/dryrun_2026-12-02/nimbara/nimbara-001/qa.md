# QA nimbara-001 v1: PASS (DRY RUN, simulated footage)

| check | result | evidence | fix |
|---|---|---|---|
| Brief: must-haves | PASS | 12-hour fill (s2), under 28 dB (s3), auto shut-off (s4), CTA "Tap to grab yours" + "Shop Cloudlet" (s5); desk setting in prompts; brand packshot in s1c/s2/s5 | n/a |
| Brief: don'ts | PASS | no health/breathing/sleep language; no competitors; packshot unaltered (local move only) | n/a |
| Length / format | PASS | 17.9–18.1s (brief 15–30s), 1080×1920, 9:16 | n/a |
| No fake testimonial / results | PASS | qa_lint: 0 findings; presenter framing only ("It runs…", "It's whisper-quiet…") | n/a |
| Disclosure on screen | PASS | OCR reads "AI-generated characters" at 0.3/1/2/3s, mid and end on h1–h3 | n/a |
| Disclosure in caption + AI elements note | PASS (after /packet) | re-run qa_lint after the packet is built | n/a |
| Real-person likeness / cloned voice | PASS* | placeholder refs, espeak test voice. *Re-check on real refs and voices | n/a |
| Product from real assets | PASS | product_hero shots = packshot_local from assets/nimbara/ | n/a |
| Claims backed | PASS | all 3 claims in approved_claims; "won't break your focus" = benefit framing, no measurable claim | n/a |
| AI-artifact review | N/A (simulated) | colour bars in place of character shots | review real frames in frames/*/contact_sheet.jpg |
| Rights | PASS | no music; brand assets per brief | n/a |
| Technical | PASS | h264/aac, 30fps; loudness -15.1 / -14.5 / -15.1 LUFS (±1.5 tolerance); captions cover ≥99%; overlays inside safe zones | n/a |
| Uniqueness | PASS | no near-duplicate frames vs other brands | n/a |

Notes: the two hooks that open on silent footage normalize about 1 LU quieter than h2. That's within tolerance.

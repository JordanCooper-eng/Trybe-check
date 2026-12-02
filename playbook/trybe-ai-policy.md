# Trybe policy on AI-generated content (verified against the live terms)

_Read 2026-12-02 from the live pages:_
- _Creator Terms of Use, effective **Feb 20, 2026**: https://jointrybe.com/creator/terms-of-service_
- _Brand Terms of Use, effective **Aug 8, 2026**: https://jointrybe.com/brand/terms-of-service_

_Trybe can change these terms "upon posting or notice" (§ intro), so re-read them quarterly._

## Bottom line
1. **The terms never mention AI-generated content, avatars or synthetic voices.** No ban, no permission.
2. **One clause seriously limits our model: §4.2(c).** Every submission carries your warranty that it
   > "truthfully and accurately reflects Creator's genuine opinion, experience, and use of the Brand's products or services."

   An ad made only from brand assets, about a product you have never used, is hard to square with that.
   Disclosing the AI doesn't fix it; this is about *your* experience. **Studio rule from now on:** you use the
   product (samples, a purchase, or app access) before any of its ads becomes UPLOAD_READY. The ad must match your genuine
   view (enforced: `max_used_product=yes` gate in `scripts/pipeline.py`). Ask Trybe support to confirm this is enough.
3. **You must tag every submission #ad or #sponsored** (§4.3) *in addition to* our AI disclosure. Enforced by `qa_lint` on the packet.
4. Trybe can remove content "at any time … in its sole discretion … even if previously approved or published" (§3.6).
5. **You carry the legal risk.** You indemnify Trybe for your content, including "false, misleading, or unsubstantiated claims" and
   FTC disclosure failures (§8.7). Trybe "does not review or monitor … Creator Content for legal compliance" (§3.3(c)).

## Clause-by-clause (Creator Terms unless noted)
| § | What it says | What it means for us |
|---|---|---|
| 1.11 | "Creator Content" includes "personal attributes (name, likeness, image, and voice) embodied therein" | Written for human creators. AI characters aren't your likeness, so tell brands plainly that the people are synthetic (packet note). |
| 2.3 / 2.5 | You may need to connect Instagram/TikTok/YouTube. Followers must be organic | You need a real creator social account. Never buy followers. |
| 3.2(k) | You may not "assign any other person to create Creator Content … without the Brand's and Trybe's prior written consent" | AI tools aren't a person. Never outsource editing or production to another human without consent. |
| 3.2(d) | No reverse-engineering the Services | Matches our "never automate the Trybe app" rule. |
| 3.6 | Sole-discretion removal for "legal, regulatory, reputational, or platform-policy risk", even after approval | The AI-acceptance risk is real. Keep disclosure strong. |
| 4.1(c) | Acceptance = brand clicks Accept **or uses the content anywhere** | Payment triggers on use, even without a click. |
| 4.1(d)/(e) | Rejected or withdrawn content: no license, no pay, you keep all rights | Rejected AI ads can be repurposed, but **never for a competing brand** (§6.4), and never near-duplicates across Trybe brands. |
| 4.1(f) | Revisions are reasonable and within the original brief | You can decline revisions that change the brief. |
| **4.2(a)** | Content "is original to Creator" and infringes nobody's IP, privacy or publicity rights | Original characters only; no real likenesses or voices; licensed or generated music only. Runway says outputs belong to you (re-check its terms). |
| **4.2(b)** | No false, misleading or deceptive statements | Our claims discipline + QA lint. |
| **4.2(c)** | Reflects your **genuine opinion, experience, and use** | **See bottom line #2: use the product first.** |
| 4.2(d) | Complies with FTC rules (16 CFR Part 255) | Plus Part 465 (fake reviews and testimonials, incl. AI) per CLAUDE.md. |
| 4.2(h) | Third-party materials (music, stock, fonts) need licenses **and must be disclosed to Trybe and the brand** | List any stock or music and its license in the packet. |
| **4.3** | Clearly disclose the material connection; at minimum **#ad or #sponsored**, not hidden | Primary text must include #ad. Failing to disclose can mean removal, lost pay or account termination. |
| 4.4 / 9.5.2 | All campaign communication stays inside the Services | Draft messages for the in-app chat only. |
| 4.5 | Samples are only for the campaign; return them if you don't deliver | Request samples, then deliver. |
| 4.6 | **Non-circumvention: active campaign + 12 months** | Never take a Trybe brand off-platform. |
| 4.7 | If you post to your own social channels: keep it up ≥30 days, no other post within 5 hours | Note this when Partnership Ads post to your handle. |
| 5.2.1 | Flat fee is **earned on Acceptance**; paid on the campaign's payout schedule | Flat-fee programs pay when the brand accepts or uses the ad. |
| 5.2.2 / 5.3 | Commission accrues on attributed results, charged at least monthly; **your rate is locked** once you join | As assumed. |
| 5.4 | Commission clawbacks only for fraud, refunds or cancellations, and chargebacks if the campaign says so | |
| 5.7 | Payment processor e.g. **Stripe** | As assumed. |
| 5.8 | **Dispute pay within 30 days** of a payout date, or you lose the claim | budget-controller should reconcile earnings promptly. |
| 6.1 | You own your content | |
| 6.2.2(c)/(d) | Flat fee → brand license perpetual and irrevocable. Commission → license depends on the brand paying | As assumed. |
| 6.2.3 | Trybe may use your name and profile in its marketing unless you opt out in writing | Your call. |
| 6.4 | Portfolio use only; no re-licensing, **no use in competing campaigns** | Matches the one-character, one-brand-per-category rule. |
| 9.4 | **Arbitration opt-out within 30 days of first using Trybe**, by mail to Trybe Legal, Austin TX | Decide soon if you care. This is not legal advice. |
| Brand 3.1.2 | Brands warrant that content they approve is truthful and substantiated | Brands also carry claim risk, so they'll care about our claims log. |
| Brand 4.8.2 | Brands must publish only through Meta/TikTok ad accounts connected to Trybe | Attribution for commission works through connected accounts. |
| Brand 4.8.4 | **AI similarity detection** (audio, visual and voice-signature) finds content reused off-platform, "even if altered, re-encoded" | Aimed at brands dodging fees, but the same tech would catch reused shots. Keep our uniqueness check. |

## Trybe support
**2026-12-02: Max decided not to contact Trybe support.** We rely on the clauses as written plus our own gates instead:
the per-brand `ai_ok` check, the product-use rule for §4.2(c), #ad in every caption (§4.3), and the on-screen AI disclosure.
The drafted questions stay in `deliverables/_messages/trybe_support_questions.md` in case that changes
(e.g. after an AI-related rejection or a §3.6 removal).

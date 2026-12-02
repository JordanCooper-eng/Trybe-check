#!/usr/bin/env python3
"""Deterministic text compliance lint for one ad (compliance-qa runs it, then reviews by eye too).

  python3 scripts/qa_lint.py deliverables/<brand>/<ad-id> [--json]

Checks every spoken line, on-screen text, caption and generation prompt in shot_plan.yaml,
plus the packet caption (packet.md "Primary text"), against Section 2 rules. Approved claims
come from assets/<brand>/brief.yaml (`approved_claims`). Exit code 1 if any FAIL.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from common import load_yaml, p

RULES = [
    # (id, severity, description, regex)
    ("TESTIMONIAL_FIRST_PERSON", "FAIL",
     "First-person consumer testimonial claiming personal use or duration (FTC 16 CFR 465: fake reviewer/experience)",
     r"\bI(?:'ve| have|'m| am)?\s+(?:been\s+)?(?:using|used|tried|taking|took|wearing|drinking|eating)\b[^.!?]{0,40}?\b(?:for|since|every day|daily)\b[^.!?]{0,25}?\b(?:\d+|a|one|two|three|four|six|several|few)\s*(?:day|week|month|year)s?\b"),
    ("TESTIMONIAL_RESULTS", "FAIL",
     "First-person personal-results claim",
     r"\b(?:my|our)\s+(?:skin|acne|hair|sleep|weight|energy|pain|anxiety|stress|digestion|gut|bloating|wrinkles|joints|mood|focus)\b[^.!?]{0,40}\b(?:clear(?:ed)?|gone|better|improved|fixed|changed|transformed|disappeared|cured)\b|\bI lost \d+|\bchanged my life\b|\bmy results\b"),
    ("FAKE_SOCIAL_PROOF", "FAIL",
     "Fake reviews, star ratings, 'real customer' or follower or social-proof indicators",
     r"★{2,}|\b[1-5](?:\.\d)?\s?(?:/\s?5\s?)?stars?\b|\bverified (?:buyer|purchase|customer|review)\b|\breal (?:customer|review|user)s?\b|\b\d[\d,.]*\s?[kKmM]?\+?\s(?:followers|reviews|five-star reviews|happy customers)\b"),
    ("HEALTH_DISEASE_CLAIM", "FAIL",
     "Disease, cure or treatment or other health claim, needs explicit brief support (and usually not allowed at all)",
     r"\b(?:cures?|cured|treats?|treatment for|heals?|prevents?|diagnos\w*|disease|diabetes|cancer|arthritis|insomnia|depression|anxiety relief|immun(?:e|ity)\s+boost\w*|boosts?\s+(?:your\s+)?immun\w*|detox\w*|burns? fat|fat[- ]burning|weight loss|lowers? (?:blood pressure|cholesterol)|anti-inflammatory)\b"),
    ("SUBSTANTIATION_PHRASE", "FAIL",
     "'Clinically proven' or 'doctor recommended' type claim, needs the brief to provide it",
     r"\bclinically (?:proven|tested|shown)\b|\bdoctor[- ]recommended\b|\bdermatologist[- ](?:approved|tested|recommended)\b|\bFDA[- ]approved\b|\bscientifically proven\b"),
    ("ABSOLUTE_CLAIM", "WARN",
     "Absolute or superlative claim, must be in the brief or on the brand's site",
     r"#1\b|\bnumber one\b|\bbest[- ]selling\b|\bguarantee[sd]?\b|\b100%\b|\bnever (?:fails|breaks)\b|\binstantly\b|\bworld'?s best\b"),
    ("REAL_PERSON_LIKENESS", "FAIL",
     "Prompt references a real person, celebrity or influencer, or asks for a voice clone",
     r"\blooks? like\s+[A-Z][a-z]+\s+[A-Z][a-z]+|\bcelebrity\b|\binfluencer\s+[A-Z]|\bin the style of\s+[A-Z][a-z]+\s+[A-Z]|\bvoice of\s+[A-Z]|\bclone (?:the |a |his |her |their )?voice\b|\bdoppelg[aä]nger\b"),
    ("GENERATED_PRODUCT_TEXT", "FAIL",
     "Prompt asks the model to render product packaging, label text or a logo (use real packshots)",
     r"\b(?:render|generate|create|draw|write)\b[^.]{0,40}\b(?:label|logo|packaging|wordmark|brand name|text on (?:the )?(?:box|bottle|can|package))\b"),
    ("BEFORE_AFTER", "FAIL",
     "Generated before/after or exaggerated result",
     r"\bbefore (?:and|&|/) after\b|\bbefore-after\b"),
]


def collect(ad: Path) -> list[tuple[str, str]]:
    plan = load_yaml(ad / "shot_plan.yaml")
    items = []
    for s in plan["shots"]:
        for field in ("dialogue", "caption", "onscreen_text", "prompt"):
            if s.get(field):
                items.append((f"{s['id']}.{field}", str(s[field])))
    packet = ad / "packet.md"
    if packet.exists():
        m = re.search(r"## Primary text.*?\n(.*?)(?:\n## |\Z)", packet.read_text(), re.S)
        if m:
            items.append(("packet.primary_text", m.group(1).strip()))
    return items


def approved_claims(brand: str) -> list[str]:
    f = p("assets", brand, "brief.yaml")
    if not f.exists():
        return []
    return [c.lower() for c in (load_yaml(f).get("approved_claims") or [])]


def lint(ad: Path) -> dict:
    plan = load_yaml(ad / "shot_plan.yaml")
    claims = approved_claims(plan["brand"])
    findings = []
    for where, text in collect(ad):
        for rid, sev, desc, rx in RULES:
            for m in re.finditer(rx, text, re.I if rid != "REAL_PERSON_LIKENESS" else 0):
                phrase = m.group(0)
                covered = any(phrase.lower() in c or c in text.lower() for c in claims) and rid in (
                    "HEALTH_DISEASE_CLAIM", "SUBSTANTIATION_PHRASE", "ABSOLUTE_CLAIM")
                if covered and rid == "HEALTH_DISEASE_CLAIM":
                    sev_eff = "WARN"  # brief-approved, but still flag for human legal check
                elif covered:
                    continue
                else:
                    sev_eff = sev
                findings.append({"rule": rid, "severity": sev_eff, "where": where, "match": phrase,
                                 "text": text[:160], "why": desc})
    # structural checks
    disc = (plan.get("disclosure") or {}).get("text", "")
    if not re.search(r"\bAI[- ]generated\b", disc, re.I):
        findings.append({"rule": "DISCLOSURE_PLAN", "severity": "FAIL", "where": "shot_plan.disclosure",
                         "match": disc, "text": disc, "why": "Plan has no on-screen AI disclosure line"})
    for s in plan["shots"]:
        if s["type"] == "product_hero":
            refs = " ".join(s.get("refs") or [])
            if f"assets/{plan['brand']}/" not in refs:
                findings.append({"rule": "PRODUCT_FROM_REAL_ASSET", "severity": "FAIL", "where": s["id"],
                                 "match": refs, "text": s.get("prompt", "")[:160],
                                 "why": "Product-hero shot must be built from a brand-supplied packshot in assets/<brand>/"})
    packet = ad / "packet.md"
    if packet.exists():
        pt = packet.read_text()
        if not re.search(r"AI[- ]generated", pt, re.I):
            findings.append({"rule": "DISCLOSURE_CAPTION", "severity": "FAIL", "where": "packet.md",
                             "match": "", "text": "", "why": "Caption/primary text lacks AI disclosure"})
        m = re.search(r"## Primary text.*?\n(.*?)(?:\n## |\Z)", pt, re.S)
        if not m or not re.search(r"#ad\b|#sponsored\b|paid partnership", m.group(1), re.I):
            findings.append({"rule": "AD_DISCLOSURE_TAG", "severity": "FAIL", "where": "packet.md", "match": "",
                             "text": "", "why": "Primary text lacks #ad / #sponsored (Trybe Creator Terms 4.3, FTC 16 CFR 255)"})
        if "AI elements used" not in pt:
            findings.append({"rule": "AI_ELEMENTS_NOTE", "severity": "FAIL", "where": "packet.md", "match": "",
                             "text": "", "why": "Missing 'AI elements used' note for the brand (Meta AI label)"})
    status = "FAIL" if any(f["severity"] == "FAIL" for f in findings) else "PASS"
    return {"status": status, "findings": findings}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ad_dir")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    res = lint(Path(a.ad_dir))
    if a.json:
        print(json.dumps(res, indent=2))
    else:
        print(f"TEXT LINT: {res['status']}")
        for f in res["findings"]:
            print(f"  [{f['severity']}] {f['rule']} @ {f['where']}: \"{f['match']}\"  ({f['why']})")
    sys.exit(1 if res["status"] == "FAIL" else 0)


if __name__ == "__main__":
    main()

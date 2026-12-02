#!/usr/bin/env python3
"""Score opportunities with config/scoring.yaml and print a ranked shortlist.

  python3 scripts/score.py            # score all rows at stage SCOUTED/AI_CHECK/SHORTLISTED, write back
  python3 scripts/score.py --explain OPP_ID
"""
from __future__ import annotations

import argparse

from common import OPPORTUNITY_COLUMNS, fnum, load_yaml, p, read_csv, today, write_csv


def interp(scale: dict, x: float) -> float:
    pts = sorted((float(k), float(v)) for k, v in scale.items())
    if x <= pts[0][0]:
        return pts[0][1]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return pts[-1][1]


def score_row(r: dict, cfg: dict) -> tuple[float, dict, str]:
    f = cfg["factors"]
    ai = (r.get("ai_ok") or "pending").lower()
    gate = {str(k).lower(): v for k, v in cfg["gate"]["ai_ok"].items()}.get(ai, "outreach_only")
    if gate == "disqualify":
        return 0.0, {}, "DISQUALIFIED: brand does not accept AI-generated content"
    parts = {}
    parts["payout_model"] = f["payout_model"]["map"].get((r.get("payout_model") or "unknown").lower(), 0.4)
    if (r.get("payout_model") or "").lower() == "flat":
        value = fnum(r.get("flat_fee_usd")) / 4  # a flat fee is worth roughly 4 attributed orders of commission
    else:
        value = fnum(r.get("commission_rate")) * fnum(r.get("est_aov_usd"))
        if fnum(r.get("commission_rate")) > 1:  # given as a percent
            value /= 100
        value += fnum(r.get("flat_fee_usd")) / 4
    parts["commission_value"] = interp(f["commission_value"]["scale"], value)
    ads = f["ad_spend_evidence"]["map"].get((r.get("ad_spend_evidence") or "unknown").lower(), 0.3)
    if (r.get("runs_ai_or_animated") or "").lower() == "yes":
        ads = min(1.0, ads + f["ad_spend_evidence"]["bonus_if_runs_ai_or_animated"])
    parts["ad_spend_evidence"] = ads
    parts["packshot_quality"] = f["packshot_quality"]["map"].get((r.get("packshot_quality") or "unknown").lower(), 0.3)
    parts["category_fit"] = f["category_fit"]["map"].get((r.get("category_fit") or r.get("category") or "other").lower(),
                                                         f["category_fit"]["map"]["other"])
    parts["compliance_risk"] = f["compliance_risk"]["map"].get((r.get("compliance_risk") or "medium").lower(), 0.55)
    cost = fnum(r.get("est_gen_cost_usd"), 15)
    parts["est_generation_cost"] = interp(f["est_generation_cost"]["scale"], cost)
    total = sum(parts[k] * f[k]["weight"] for k in parts)
    note = "" if gate == "pass" else "AI acceptance PENDING: outreach only, no creative"
    return round(total, 1), parts, note


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--explain")
    a = ap.parse_args()
    cfg = load_yaml(p("config", "scoring.yaml"))
    path = p("data", "opportunities.csv")
    rows = read_csv(path)
    for r in rows:
        if a.explain and r["opp_id"] != a.explain:
            continue
        s, parts, note = score_row(r, cfg)
        if a.explain:
            print(f"{r['opp_id']} score {s}  {note}")
            for k, v in parts.items():
                print(f"  {k:<22} {v:.2f} x {cfg['factors'][k]['weight']:>3} = {v * cfg['factors'][k]['weight']:.1f}")
            return
        if r.get("stage") in ("", "SCOUTED", "AI_CHECK", "SHORTLISTED"):
            r["score"] = str(s)
            r["updated"] = today()
            if note and note not in r.get("notes", ""):
                r["notes"] = (r.get("notes", "") + " | " + note).strip(" |")
    write_csv(path, rows, OPPORTUNITY_COLUMNS)
    sl = cfg["shortlist"]
    ranked = sorted([r for r in rows if r.get("stage") in ("", "SCOUTED", "AI_CHECK", "SHORTLISTED")],
                    key=lambda r: -fnum(r["score"]))
    print(f"{'rank':<5}{'opp_id':<28}{'brand':<16}{'score':>6}  {'ai_ok':<8} rationale")
    for i, r in enumerate(ranked[: sl["max_items"]], 1):
        flag = "" if fnum(r["score"]) >= sl["min_score"] else " (below min)"
        print(f"{i:<5}{r['opp_id']:<28}{r['brand']:<16}{r['score']:>6}  {r['ai_ok']:<8} {r.get('rationale','')}{flag}")


if __name__ == "__main__":
    main()

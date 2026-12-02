#!/usr/bin/env python3
"""Pre-generation cost estimate for one ad from its machine-readable shot plan.

  python3 scripts/estimate.py deliverables/<brand>/<ad-id>/shot_plan.yaml [--update-submission]

Per shot: stills (keyframes) + draft motion (cheap model) x takes + final render x final_takes
+ voice lines. Writes estimate.md and estimate.json next to the plan and compares against the
per-ad cap, remaining monthly credits and the storyboard threshold.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path

from budget_core import EstimateError, estimate_credits, totals
from common import SUBMISSION_COLUMNS, load_yaml, p, read_csv, today, write_csv


def estimate_plan(plan: dict, pricing: dict) -> dict:
    default_takes = int(pricing.get("default_takes_per_keeper", 3))
    voice_model = plan.get("voice_model", "eleven_v4")
    lines, total = [], 0.0
    for s in plan["shots"]:
        dur = float(s["duration"])
        takes = int(s.get("takes", default_takes))
        final_takes = int(s.get("final_takes", 2))
        item = {"shot": s["id"], "type": s["type"], "duration": dur, "parts": []}

        def add(label, model, params, mult=1):
            c = estimate_credits(model, params, pricing) * mult
            item["parts"].append({"stage": label, "model": model, "x": mult, "credits": round(c, 1)})
            return c

        c = 0.0
        if s.get("source") == "packshot_local":   # local ffmpeg move on the real packshot: free
            item["parts"].append({"stage": "local", "model": "ffmpeg", "x": 1, "credits": 0})
        else:
            if s.get("still_model"):
                c += add("still", s["still_model"], {}, int(s.get("still_takes", 2)))
            if s.get("draft_model"):
                c += add("draft", s["draft_model"], {"duration": dur, "audio": False}, takes)
            if s.get("final_model"):
                c += add("final", s["final_model"], {"duration": dur, "audio": s.get("audio", False)}, final_takes)
        if s.get("lipsync") == "runway_avatar":
            c += add("lipsync", "runway-talking-video", {"text": s.get("dialogue") or "x" * int(dur * 15)}, final_takes)
        if s.get("dialogue") and s.get("lipsync") not in ("native_audio",):
            c += add("voice", voice_model, {"text": s["dialogue"]}, 2)
        item["credits"] = round(c, 1)
        total += c
        lines.append(item)
    return {"shots": lines, "total_credits": round(total, 1)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("--update-submission", action="store_true")
    a = ap.parse_args()
    plan_path = Path(a.plan)
    plan = load_yaml(plan_path)
    pricing = load_yaml(p("config", "pricing.yaml"))
    budget = load_yaml(p("config", "budget.yaml"))
    upc = float(pricing["usd_per_credit"])
    try:
        est = estimate_plan(plan, pricing)
    except EstimateError as e:
        raise SystemExit(f"ESTIMATE BLOCKED: {e}")
    usd = est["total_credits"] * upc
    t = totals(read_csv(p("data", "ledger.csv")), plan["brand"], plan["ad_id"])
    left_credits = float(budget["monthly_credit_cap"]) - t.credits_month
    checks = {
        "per_ad_cap_ok": t.ad_usd + usd <= float(budget["per_ad_cap_usd"]),
        "monthly_credits_ok": est["total_credits"] <= left_credits,
        "per_brand_ok": t.brand_month_usd + usd <= float(budget["per_brand_cap_usd"]),
        "storyboard_required": usd > float(budget["storyboard_threshold_usd"]),
        "reserve_hit": (t.credits_month + est["total_credits"]) / float(budget["monthly_credit_cap"])
                       >= float(budget["reserve_pct"]),
    }
    est.update(usd=round(usd, 2), ad_spent_usd=round(t.ad_usd, 2), monthly_credits_left=left_credits,
               checks=checks, date=today(), provisional=True)
    (plan_path.parent / "estimate.json").write_text(json.dumps(est, indent=2))

    md = [f"# Cost estimate: {plan['ad_id']} ({plan['brand']})", "",
          f"_Generated {dt.datetime.now():%Y-%m-%d %H:%M}. Uses API rates in config/pricing.yaml; "
          "verify them against Runway's in-app costs (Max plan) before relying on this._", "",
          "| shot | type | dur | breakdown | credits |", "|---|---|---|---|---|"]
    for s in est["shots"]:
        br = "; ".join(f"{x['stage']} {x['model']} x{x['x']}={x['credits']}" for x in s["parts"])
        md.append(f"| {s['shot']} | {s['type']} | {s['duration']:.0f}s | {br} | {s['credits']} |")
    md += ["", f"**Total: {est['total_credits']:.0f} credits ≈ ${usd:.2f}** "
               f"(per-ad cap ${budget['per_ad_cap_usd']}, already spent on this ad ${t.ad_usd:.2f})", "",
           f"- Per-ad cap: {'OK' if checks['per_ad_cap_ok'] else '**OVER — redesign or get Max to approve**'}",
           f"- Monthly credits left: {left_credits:.0f} → {'OK' if checks['monthly_credits_ok'] else '**NOT ENOUGH**'}",
           f"- Per-brand cap: {'OK' if checks['per_brand_ok'] else '**OVER**'}",
           f"- Storyboard contact sheet required before video: {'YES' if checks['storyboard_required'] else 'no'} "
           f"(threshold ${budget['storyboard_threshold_usd']})",
           f"- 80% reserve reached after this ad: {'YES — Max will be asked per call' if checks['reserve_hit'] else 'no'}"]
    (plan_path.parent / "estimate.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))

    if a.update_submission:
        path = p("data", "submissions.csv")
        rows = read_csv(path)
        for r in rows:
            if r["ad_id"] == plan["ad_id"]:
                r["est_usd"] = f"{usd:.2f}"
                r["storyboard_required"] = "yes" if checks["storyboard_required"] else "no"
                r["length_s"] = str(plan.get("length_target_s", ""))
                r["model_mix"] = "+".join(sorted({s.get("final_model", "local") or "local" for s in plan["shots"]}))
                r["character_ids"] = ";".join(plan.get("characters", []))
                r["updated"] = today()
        write_csv(path, rows, SUBMISSION_COLUMNS)


if __name__ == "__main__":
    main()

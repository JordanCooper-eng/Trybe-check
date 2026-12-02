#!/usr/bin/env python3
"""Ledger CLI (budget-controller and video-producer use this; never hand-edit ledger.csv).

  set-active   --brand B --ad-id A [--shot-id S] [--kind ad|cast]  attribute upcoming paid calls
  clear-active
  actual       --ad-id A [--shot-id S] --credits N [--note ...]      settle the latest matching pending row
  void         --ad-id A [--shot-id S] --note "why"                  void the latest pending row (call never ran)
  add          --category C --usd X [--credits N] [--brand B] [--ad-id A] [--model M] --note "..."   actual cash spend
  ensure-subscriptions                                               log this month's subscription rows once
  summary      [--month YYYY-MM] [--json]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys

from budget_core import totals
from common import (LEDGER_CATEGORIES, LEDGER_COLUMNS, append_csv, fnum, load_yaml, p,
                    read_csv, today, write_csv)


def upc() -> float:
    return float(load_yaml(p("config", "pricing.yaml")).get("usd_per_credit", 0.01))


def cmd_set_active(a):
    job = {"brand": a.brand, "ad_id": a.ad_id, "shot_id": a.shot_id or "", "kind": a.kind,
           "set_at": dt.datetime.now().isoformat(timespec="seconds")}
    p("data", "active_job.json").write_text(json.dumps(job, indent=2))
    print(f"active job: {job}")


def cmd_clear_active(a):
    f = p("data", "active_job.json")
    if f.exists():
        f.unlink()
    print("active job cleared")


def _latest_pending(rows, ad_id, shot_id):
    for i in range(len(rows) - 1, -1, -1):
        r = rows[i]
        if r["status"] == "pending" and r["ad_id"] == ad_id and (not shot_id or r["shot_id"] == shot_id):
            return i
    return None


def cmd_actual(a):
    path = p("data", "ledger.csv")
    rows = read_csv(path)
    i = _latest_pending(rows, a.ad_id, a.shot_id)
    if i is None:
        sys.exit(f"no pending row for ad {a.ad_id} shot {a.shot_id or '*'}")
    est = rows[i]["credits"]
    rows[i].update(credits=f"{a.credits:.2f}", usd=f"{a.credits * upc():.2f}", status="actual",
                   note=f"{rows[i]['note']}; est={est}; {a.note or ''}".strip("; "))
    write_csv(path, rows, LEDGER_COLUMNS)
    print(f"settled row {i}: est {est} -> actual {a.credits} credits")


def cmd_void(a):
    path = p("data", "ledger.csv")
    rows = read_csv(path)
    i = _latest_pending(rows, a.ad_id, a.shot_id)
    if i is None:
        sys.exit("no pending row to void")
    rows[i].update(status="void", note=f"{rows[i]['note']}; VOID: {a.note}")
    write_csv(path, rows, LEDGER_COLUMNS)
    print(f"voided row {i}")


def cmd_add(a):
    if a.category not in LEDGER_CATEGORIES:
        sys.exit(f"category must be one of {sorted(LEDGER_CATEGORIES)}")
    append_csv(p("data", "ledger.csv"), {
        "date": a.date or today(), "category": a.category, "brand": a.brand or "", "ad_id": a.ad_id or "",
        "shot_id": a.shot_id or "", "model": a.model or "", "credits": a.credits or "",
        "usd": f"{a.usd:.2f}", "note": a.note, "status": "actual"}, LEDGER_COLUMNS)
    print("added")


def cmd_ensure_subs(a):
    budget = load_yaml(p("config", "budget.yaml"))
    month = dt.date.today().strftime("%Y-%m")
    rows = read_csv(p("data", "ledger.csv"))
    for s in budget.get("subscriptions", []) or []:
        tag = f"subscription:{s['name']}:{month}"
        if any(tag in r["note"] for r in rows):
            continue
        append_csv(p("data", "ledger.csv"), {
            "date": f"{month}-{int(s.get('billing_day', 1)):02d}", "category": "subscription",
            "usd": f"{float(s['usd_per_month']):.2f}", "note": tag, "status": "actual"}, LEDGER_COLUMNS)
        print(f"logged {tag}")


def summary(month: str | None = None) -> dict:
    budget = load_yaml(p("config", "budget.yaml"))
    rows = read_csv(p("data", "ledger.csv"))
    month = month or dt.date.today().strftime("%Y-%m")
    t = totals(rows, "", "", month)
    by_ad, by_brand, pending = {}, {}, 0.0
    for r in rows:
        if r["status"] == "void" or not r["date"].startswith(month):
            continue
        u = fnum(r["usd"])
        if r["ad_id"]:
            by_ad[r["ad_id"]] = by_ad.get(r["ad_id"], 0) + u
        if r["brand"]:
            by_brand[r["brand"]] = by_brand.get(r["brand"], 0) + u
        if r["status"] == "pending":
            pending += fnum(r["credits"])
    return {
        "month": month,
        "credits_used": round(t.credits_month, 2), "credit_cap": budget["monthly_credit_cap"],
        "credits_pending_unsettled": round(pending, 2),
        "cash_spent_usd": round(t.cash_month, 2), "cash_cap_usd": budget["monthly_cap_usd"],
        "credit_utilization": round(t.credits_month / budget["monthly_credit_cap"], 3),
        "cash_utilization": round(t.cash_month / budget["monthly_cap_usd"], 3),
        "reserve_pct": budget["reserve_pct"], "at_reserve": budget["at_reserve"],
        "usd_by_ad": {k: round(v, 2) for k, v in by_ad.items()},
        "usd_by_brand": {k: round(v, 2) for k, v in by_brand.items()},
        "per_ad_cap_usd": budget["per_ad_cap_usd"], "per_brand_cap_usd": budget["per_brand_cap_usd"],
    }


def cmd_summary(a):
    s = summary(a.month)
    if a.json:
        print(json.dumps(s, indent=2))
        return
    print(f"Budget {s['month']}: credits {s['credits_used']:.0f}/{s['credit_cap']} "
          f"({s['credit_utilization']:.0%}), {s['credits_pending_unsettled']:.0f} pending | "
          f"cash ${s['cash_spent_usd']:.2f}/${s['cash_cap_usd']} ({s['cash_utilization']:.0%}) | "
          f"reserve {s['reserve_pct']:.0%} -> {s['at_reserve']}")
    for k, v in s["usd_by_ad"].items():
        print(f"  ad {k}: ${v:.2f} / ${s['per_ad_cap_usd']}")
    for k, v in s["usd_by_brand"].items():
        print(f"  brand {k}: ${v:.2f} / ${s['per_brand_cap_usd']}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("set-active"); s.add_argument("--brand", required=True); s.add_argument("--ad-id", required=True)
    s.add_argument("--shot-id"); s.add_argument("--kind", default="ad", choices=["ad", "cast"]); s.set_defaults(f=cmd_set_active)
    sub.add_parser("clear-active").set_defaults(f=cmd_clear_active)
    s = sub.add_parser("actual"); s.add_argument("--ad-id", required=True); s.add_argument("--shot-id")
    s.add_argument("--credits", type=float, required=True); s.add_argument("--note"); s.set_defaults(f=cmd_actual)
    s = sub.add_parser("void"); s.add_argument("--ad-id", required=True); s.add_argument("--shot-id")
    s.add_argument("--note", required=True); s.set_defaults(f=cmd_void)
    s = sub.add_parser("add")
    for k in ("--category", "--note"):
        s.add_argument(k, required=True)
    s.add_argument("--usd", type=float, required=True)
    for k in ("--credits", "--brand", "--ad-id", "--shot-id", "--model", "--date"):
        s.add_argument(k)
    s.set_defaults(f=cmd_add)
    sub.add_parser("ensure-subscriptions").set_defaults(f=cmd_ensure_subs)
    s = sub.add_parser("summary"); s.add_argument("--month"); s.add_argument("--json", action="store_true"); s.set_defaults(f=cmd_summary)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()

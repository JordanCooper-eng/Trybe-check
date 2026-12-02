#!/usr/bin/env python3
"""Reports: daily status, budget/unit economics + kill rules, weekly P&L, earnings import.

  python3 scripts/report.py status            -> reports/status_<date>.md (+ stdout)
  python3 scripts/report.py budget            -> ledger summary, caps, cost per keeper, kill-rule flags
  python3 scripts/report.py pnl [--week-of YYYY-MM-DD]  -> reports/pnl_<week>.md
  python3 scripts/report.py add-earning --date D --payer P --brand B --amount X [--ad-id A] [--program-type T] [--type commission|flat|bonus|retainer] [--source-file F]
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
from collections import defaultdict

from common import EARNINGS_COLUMNS, append_csv, fnum, load_yaml, p, read_csv, today
from ledger import summary

NEEDS_MAX = {
    "SHORTLISTED": "pick which programs to pursue (/scout shortlist)",
    "MAX_SELECTED": "join the program in the Trybe app, then tell me",
    "ESTIMATED": "approve the script + shot plan + cost (/new-ad output)",
    "STORYBOARDED": "approve the storyboard contact sheet",
    "QA_PASSED": "approve the final cut",
    "UPLOAD_READY": "upload in the Trybe app, then /log-submission",
    "REVISION_REQUESTED": "review brand feedback -> /revise",
}


def week_bounds(d: dt.date) -> tuple[dt.date, dt.date]:
    start = d - dt.timedelta(days=d.weekday())
    return start, start + dt.timedelta(days=6)


def gen_logs() -> list[dict]:
    rows = []
    for f in p("deliverables").glob("*/*/gen_log.csv"):
        rows += read_csv(f, required=False)
    return rows


def takes_per_keeper() -> dict:
    by = defaultdict(lambda: {"takes": 0, "keepers": 0, "credits": 0.0})
    for r in gen_logs():
        if r.get("stage") not in ("draft", "final"):
            continue
        k = (r.get("shot_type", "?"), r.get("model", "?"))
        by[k]["takes"] += 1
        by[k]["credits"] += fnum(r.get("credits"))
        by[k]["keepers"] += r.get("keeper", "").lower() == "yes"
    return by


def kill_flags() -> list[str]:
    b = load_yaml(p("config", "budget.yaml"))["kill_rules"]
    subs = read_csv(p("data", "submissions.csv"))
    earn = read_csv(p("data", "earnings.csv"))
    flags = []
    earned = defaultdict(float)
    for e in earn:
        earned[e["brand"]] += fnum(e["amount_usd"])
    approved = defaultdict(list)
    for s in subs:
        if s["status"] in ("APPROVED", "RUNNING", "EARNING") and s.get("decision_date"):
            approved[s["brand"]].append(dt.date.fromisoformat(s["decision_date"]))
    for brand, dates in approved.items():
        if len(dates) >= b["brand_min_approved"] and earned[brand] == 0 and \
                (dt.date.today() - min(dates)).days >= b["brand_no_earnings_days"]:
            flags.append(f"KILL? brand {brand}: {len(dates)} approved ads, $0 earned after {b['brand_no_earnings_days']}+ days")
    for dim in ("format", "character_ids"):
        tally = defaultdict(lambda: [0, 0])
        for s in subs:
            if s["status"] in ("APPROVED", "REJECTED", "RUNNING", "EARNING", "REVISION_REQUESTED", "RETIRED") and s.get("decision"):
                for key in (s[dim] or "?").split(";"):
                    tally[key][0] += 1
                    tally[key][1] += s["decision"] == "REJECTED"
        for key, (n, rej) in tally.items():
            if n >= b["reject_min_submissions"] and rej / n > b["reject_rate_threshold"]:
                flags.append(f"KILL? {dim} {key}: {rej}/{n} rejected")
    for (stype, model), v in takes_per_keeper().items():
        if v["keepers"] and v["takes"] / v["keepers"] > b["max_takes_per_keeper"]:
            flags.append(f"REDESIGN shot type {stype} on {model}: {v['takes'] / v['keepers']:.1f} takes per keeper")
    return flags


def cmd_budget(_):
    s = summary()
    print(f"# Budget {s['month']}\n")
    print(f"- Runway credits: {s['credits_used']:.0f} / {s['credit_cap']} ({s['credit_utilization']:.0%}); "
          f"{s['credits_pending_unsettled']:.0f} still pending (estimates not yet settled)")
    print(f"- Cash: ${s['cash_spent_usd']:.2f} / ${s['cash_cap_usd']} ({s['cash_utilization']:.0%})")
    print(f"- Reserve at {s['reserve_pct']:.0%} -> {s['at_reserve']}")
    for k, v in s["usd_by_ad"].items():
        print(f"- ad {k}: ${v:.2f} / ${s['per_ad_cap_usd']}")
    for k, v in s["usd_by_brand"].items():
        print(f"- brand {k}: ${v:.2f} / ${s['per_brand_cap_usd']}")
    print("\n## Unit economics")
    subs = read_csv(p("data", "submissions.csv"))
    earn = read_csv(p("data", "earnings.csv"))
    led = [r for r in read_csv(p("data", "ledger.csv")) if r["status"] != "void"]
    spend_by_ad = defaultdict(float)
    for r in led:
        if r["ad_id"]:
            spend_by_ad[r["ad_id"]] += fnum(r["usd"])
    submitted = [s for s in subs if s["status"] in ("SUBMITTED", "REVISION_REQUESTED", "APPROVED", "REJECTED", "RUNNING", "EARNING", "RETIRED")]
    approved = [s for s in subs if s["status"] in ("APPROVED", "RUNNING", "EARNING")]
    gen_spend = sum(spend_by_ad.values())
    secs = sum(fnum(s["length_s"]) for s in submitted)
    total_earn = sum(fnum(e["amount_usd"]) for e in earn)
    print(f"- generation spend (all-time): ${gen_spend:.2f}; submitted ads {len(submitted)}; approved {len(approved)}")
    print(f"- cost per submitted ad: {'$%.2f' % (gen_spend / len(submitted)) if submitted else 'n/a'}; "
          f"per approved ad: {'$%.2f' % (gen_spend / len(approved)) if approved else 'n/a'}; "
          f"per finished second: {'$%.2f' % (gen_spend / secs) if secs else 'n/a'}")
    print(f"- earnings (all-time): ${total_earn:.2f}; ROI: {'%.0f%%' % ((total_earn - gen_spend) / gen_spend * 100) if gen_spend else 'n/a'}")
    firsts = sorted(e["date"] for e in earn)
    firstled = sorted(r["date"] for r in led)
    if firsts and firstled:
        print(f"- days to first dollar: {(dt.date.fromisoformat(firsts[0]) - dt.date.fromisoformat(firstled[0])).days}")
    tpk = takes_per_keeper()
    if tpk:
        print("\n| shot type | model | takes | keepers | takes/keeper | credits/keeper |\n|---|---|---|---|---|---|")
        for (st, m), v in sorted(tpk.items()):
            k = v["keepers"] or 1
            print(f"| {st} | {m} | {v['takes']} | {v['keepers']} | {v['takes'] / k:.1f} | {v['credits'] / k:.0f} |")
    flags = kill_flags()
    print("\n## Kill-rule flags\n" + ("\n".join(f"- {f}" for f in flags) if flags else "- none"))


def cmd_status(_):
    opps = read_csv(p("data", "opportunities.csv"))
    subs = read_csv(p("data", "submissions.csv"))
    counts = defaultdict(int)
    for o in opps:
        counts[o["stage"] or "SCOUTED"] += 1
    for s in subs:
        counts[s["status"]] += 1
    s = summary()
    wk0, wk1 = week_bounds(dt.date.today())
    earn_wk = sum(fnum(e["amount_usd"]) for e in read_csv(p("data", "earnings.csv"))
                  if wk0.isoformat() <= e["date"] <= wk1.isoformat())
    lines = [f"# Status {today()}", "", "## Pipeline"]
    lines += [f"- {k}: {v}" for k, v in counts.items()] or ["- (empty)"]
    lines += ["", "## Needs Max today"]
    todo = [f"- {o['opp_id']} ({o['brand']}): {NEEDS_MAX[o['stage']]}" for o in opps if o["stage"] in NEEDS_MAX]
    todo += [f"- {x['ad_id']} ({x['brand']}): {NEEDS_MAX[x['status']]}" for x in subs if x["status"] in NEEDS_MAX]
    todo += [f"- {o['opp_id']} ({o['brand']}): AI acceptance pending — send the drafted message" for o in opps
             if o["ai_ok"] == "pending" and o["stage"] in ("AI_CHECK", "SHORTLISTED")]
    lines += todo or ["- nothing"]
    lines += ["", "## Budget",
              f"- credits {s['credits_used']:.0f}/{s['credit_cap']} ({s['credit_utilization']:.0%}), cash ${s['cash_spent_usd']:.2f}/${s['cash_cap_usd']} ({s['cash_utilization']:.0%})",
              "", "## Earnings this week", f"- ${earn_wk:.2f} ({wk0} to {wk1})"]
    flags = kill_flags()
    if flags:
        lines += ["", "## Flags"] + [f"- {f}" for f in flags]
    out = "\n".join(lines) + "\n"
    (p("reports") / f"status_{today()}.md").write_text(out)
    print(out)


def cmd_pnl(a):
    d = dt.date.fromisoformat(a.week_of) if a.week_of else dt.date.today()
    w0, w1 = week_bounds(d)
    inside = lambda x: w0.isoformat() <= x <= w1.isoformat()  # noqa: E731
    inc = defaultdict(float)
    for e in read_csv(p("data", "earnings.csv")):
        if inside(e["date"]):
            inc[e["payer"] or "Trybe (Stripe Connect)"] += fnum(e["amount_usd"])
    exp = defaultdict(float)
    for r in read_csv(p("data", "ledger.csv")):
        if r["status"] == "actual" and inside(r["date"]) and r["category"] != "runway_credits":
            exp[r["category"]] += fnum(r["usd"])
    credits_used = sum(fnum(r["credits"]) for r in read_csv(p("data", "ledger.csv"))
                       if r["status"] in ("actual", "pending") and inside(r["date"]) and r["category"] == "runway_credits")
    lines = [f"# Weekly P&L {w0} to {w1}", "",
             "_Bookkeeping summary for Schedule C / 1099 prep. Not tax advice._", "", "## Income by payer"]
    lines += [f"- {k}: ${v:.2f}" for k, v in inc.items()] or ["- none"]
    lines += ["", "## Expenses (cash, by category)"]
    lines += [f"- {k}: ${v:.2f}" for k, v in exp.items()] or ["- none"]
    lines += ["", f"Runway plan credits consumed (covered by the subscription, not extra cash): {credits_used:.0f}",
              "", f"**Net (cash): ${sum(inc.values()) - sum(exp.values()):.2f}**"]
    out = "\n".join(lines) + "\n"
    (p("reports") / f"pnl_{w0}.md").write_text(out)
    print(out)


def cmd_add_earning(a):
    append_csv(p("data", "earnings.csv"), {"date": a.date, "payer": a.payer, "brand": a.brand, "ad_id": a.ad_id or "",
                                           "program_type": a.program_type or "", "type": a.type or "",
                                           "amount_usd": f"{a.amount:.2f}", "source_file": a.source_file or "",
                                           "note": a.note or ""}, EARNINGS_COLUMNS)
    print("earning logged")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status").set_defaults(f=cmd_status)
    sub.add_parser("budget").set_defaults(f=cmd_budget)
    s = sub.add_parser("pnl"); s.add_argument("--week-of"); s.set_defaults(f=cmd_pnl)
    s = sub.add_parser("add-earning")
    for k in ("--date", "--payer", "--brand"):
        s.add_argument(k, required=True)
    s.add_argument("--amount", type=float, required=True)
    for k in ("--ad-id", "--program-type", "--type", "--source-file", "--note"):
        s.add_argument(k)
    s.set_defaults(f=cmd_add_earning)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Pipeline state machine. Only the orchestrator (main session) runs `advance`.

Opportunity stages live in data/opportunities.csv (column `stage`):
  SCOUTED -> AI_CHECK -> SHORTLISTED -> MAX_SELECTED -> JOINED -> BRIEFED
Ad stages live in data/submissions.csv (column `status`):
  SCRIPTED -> CAST -> ESTIMATED -> MAX_APPROVED_PLAN -> STORYBOARDED -> GENERATING -> EDITED
  -> QA_PASSED -> MAX_APPROVED_FINAL -> UPLOAD_READY -> SUBMITTED
  -> REVISION_REQUESTED | APPROVED | REJECTED -> RUNNING -> EARNING -> RETIRED

Gate stages (MAX_*) and SUBMITTED need --max-confirmed, which means Max said yes in this conversation.

  python3 scripts/pipeline.py advance <id> <STATUS> [--max-confirmed] [--note ...]
  python3 scripts/pipeline.py new-ad --ad-id A --opp-id O --brand B --concept C --format F
  python3 scripts/pipeline.py show [<id>]
"""
from __future__ import annotations

import argparse
import sys

from common import (OPPORTUNITY_COLUMNS, SUBMISSION_COLUMNS, p, read_csv, today, write_csv)

OPP_STAGES = ["SCOUTED", "AI_CHECK", "SHORTLISTED", "MAX_SELECTED", "JOINED", "BRIEFED"]
AD_STAGES = ["SCRIPTED", "CAST", "ESTIMATED", "MAX_APPROVED_PLAN", "STORYBOARDED", "GENERATING",
             "EDITED", "QA_PASSED", "MAX_APPROVED_FINAL", "UPLOAD_READY", "SUBMITTED"]
OUTCOMES = ["REVISION_REQUESTED", "APPROVED", "REJECTED"]
POST = ["RUNNING", "EARNING", "RETIRED"]
GATES = {"MAX_SELECTED", "MAX_APPROVED_PLAN", "MAX_APPROVED_FINAL", "SUBMITTED", "JOINED"}
# Allowed extra moves beyond "next stage in order"
EXTRA = {
    "AI_CHECK": {"SCOUTED", "RETIRED"},          # ai_ok=no -> RETIRED
    "SCOUTED": {"RETIRED"},
    "SHORTLISTED": {"RETIRED"},
    "MAX_APPROVED_PLAN": {"GENERATING"},          # storyboard not required
    "GENERATING": {"STORYBOARDED"},
    "EDITED": {"GENERATING"},                     # QA FAIL -> fix shots
    "QA_PASSED": {"GENERATING", "EDITED"},
    "SUBMITTED": set(OUTCOMES),
    "REVISION_REQUESTED": {"GENERATING", "EDITED", "SUBMITTED", "RETIRED"},
    "APPROVED": {"RUNNING", "EARNING", "RETIRED"},
    "REJECTED": {"RETIRED"},
    "RUNNING": {"EARNING", "RETIRED"},
    "EARNING": {"RETIRED"},
}


def allowed_next(cur: str) -> set[str]:
    seq = OPP_STAGES if cur in OPP_STAGES else AD_STAGES
    nxt = set()
    if cur in seq and seq.index(cur) + 1 < len(seq):
        nxt.add(seq[seq.index(cur) + 1])
    nxt |= EXTRA.get(cur, set())
    nxt.add("RETIRED")
    return nxt


def advance(item_id: str, status: str, max_confirmed: bool, note: str = "") -> str:
    status = status.upper()
    if status in GATES and not max_confirmed:
        sys.exit(f"{status} is a Max gate: pass --max-confirmed only after Max approved it explicitly.")
    for fname, cols, key, field in (("opportunities.csv", OPPORTUNITY_COLUMNS, "opp_id", "stage"),
                                    ("submissions.csv", SUBMISSION_COLUMNS, "ad_id", "status")):
        path = p("data", fname)
        rows = read_csv(path)
        for r in rows:
            if r[key] == item_id:
                cur = r[field] or ("SCOUTED" if field == "stage" else "SCRIPTED")
                if status not in allowed_next(cur):
                    sys.exit(f"Illegal transition {cur} -> {status}. Allowed: {sorted(allowed_next(cur))}")
                if field == "status" and status == "UPLOAD_READY" and r.get("max_used_product", "").lower() != "yes":
                    sys.exit("UPLOAD_READY blocked: Trybe Creator Terms 4.2(c) make Max warrant the content reflects his "
                             "genuine opinion, experience and use of the product. Set max_used_product=yes in "
                             "submissions.csv only after Max confirms he has used it and agrees with every claim.")
                r[field] = status
                r["updated"] = today()
                if note:
                    r["notes"] = (r.get("notes", "") + f" | {today()} {status}: {note}").strip(" |")
                if field == "status" and status == "SUBMITTED":
                    r["submitted_date"] = today()
                if field == "status" and status in OUTCOMES:
                    r["decision"], r["decision_date"] = status, today()
                write_csv(path, rows, cols)
                return f"{item_id}: {cur} -> {status}"
    sys.exit(f"{item_id} not found in opportunities.csv or submissions.csv")


def new_ad(a) -> None:
    path = p("data", "submissions.csv")
    rows = read_csv(path)
    if any(r["ad_id"] == a.ad_id for r in rows):
        sys.exit(f"{a.ad_id} already exists")
    opps = {r["opp_id"]: r for r in read_csv(p("data", "opportunities.csv"))}
    opp = opps.get(a.opp_id)
    if not opp or opp["stage"] != "BRIEFED":
        sys.exit(f"Opportunity {a.opp_id} must be at BRIEFED (Max selected + joined + brief in hand).")
    if opp["ai_ok"] != "yes":
        sys.exit(f"Opportunity {a.opp_id} has ai_ok={opp['ai_ok']}. Nothing goes to creative until it's yes.")
    rows.append({"ad_id": a.ad_id, "opp_id": a.opp_id, "brand": a.brand, "concept": a.concept,
                 "format": a.format, "status": "SCRIPTED", "qa_fail_count": "0", "revision_count": "0",
                 "storyboard_approved": "no", "updated": today()})
    write_csv(path, rows, SUBMISSION_COLUMNS)
    print(f"created {a.ad_id} at SCRIPTED")


def show(item_id: str | None) -> None:
    for fname, key, field in (("opportunities.csv", "opp_id", "stage"), ("submissions.csv", "ad_id", "status")):
        for r in read_csv(p("data", fname)):
            if item_id in (None, r[key]):
                print(f"{fname.split('.')[0]:<13} {r[key]:<22} {r.get('brand',''):<16} {r[field]}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("advance"); s.add_argument("item_id"); s.add_argument("status")
    s.add_argument("--max-confirmed", action="store_true"); s.add_argument("--note", default="")
    s = sub.add_parser("new-ad")
    for k in ("--ad-id", "--opp-id", "--brand", "--concept", "--format"):
        s.add_argument(k, required=True)
    s = sub.add_parser("show"); s.add_argument("item_id", nargs="?")
    a = ap.parse_args()
    if a.cmd == "advance":
        print(advance(a.item_id, a.status, a.max_confirmed, a.note))
    elif a.cmd == "new-ad":
        new_ad(a)
    else:
        show(a.item_id)


if __name__ == "__main__":
    main()

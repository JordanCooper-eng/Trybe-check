#!/usr/bin/env python3
"""Inbox intake helpers. The business-manager agent reads screenshots and text itself (it's
multimodal). This script handles bookkeeping and CSV exports.

  python3 scripts/ingest.py list                       # unprocessed files in inbox/
  python3 scripts/ingest.py upsert-opp key=value ...   # add or update an opportunity row (by opp_id)
  python3 scripts/ingest.py import-csv FILE            # Trybe listing CSV export -> opportunities.csv
  python3 scripts/ingest.py done FILE                  # move a handled file to inbox/processed/
"""
from __future__ import annotations

import csv
import re
import shutil
import sys

from common import OPPORTUNITY_COLUMNS, p, read_csv, today, write_csv

HEADER_MAP = {  # lowercase export header -> our column
    "brand": "brand", "brand name": "brand", "program": "program_name", "program name": "program_name",
    "category": "category", "website": "brand_url", "url": "brand_url", "payout": "payout_model",
    "payout type": "payout_model", "commission": "commission_rate", "commission rate": "commission_rate",
    "flat fee": "flat_fee_usd", "fee": "flat_fee_usd", "aov": "est_aov_usd",
}


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:24].strip("-")


def upsert(fields: dict) -> str:
    path = p("data", "opportunities.csv")
    rows = read_csv(path)
    if not fields.get("opp_id"):
        fields["opp_id"] = slug(fields.get("brand", "unknown"))[:14].strip("-") + "-" + slug(fields.get("program_name", "main"))[:10].strip("-")
    for r in rows:
        if r["opp_id"] == fields["opp_id"]:
            r.update({k: v for k, v in fields.items() if v != ""})
            r["updated"] = today()
            break
    else:
        if not fields.get("brand"):
            sys.exit(f"opp_id {fields['opp_id']} not found and no brand given (typo in opp_id?)")
        fields.setdefault("stage", "SCOUTED")
        fields.setdefault("ai_ok", "pending")
        fields["first_seen"] = fields["updated"] = today()
        rows.append(fields)
    write_csv(path, rows, OPPORTUNITY_COLUMNS)
    return fields["opp_id"]


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    cmd = sys.argv[1]
    inbox = p("inbox")
    if cmd == "list":
        for f in sorted(inbox.iterdir()):
            if f.is_file() and not f.name.startswith("."):
                print(f.relative_to(p()))
    elif cmd == "upsert-opp":
        fields = dict(kv.split("=", 1) for kv in sys.argv[2:])
        bad = set(fields) - set(OPPORTUNITY_COLUMNS)
        if bad:
            sys.exit(f"unknown columns: {bad}")
        print(upsert(fields))
    elif cmd == "import-csv":
        with open(sys.argv[2], newline="") as f:
            for row in csv.DictReader(f):
                fields = {HEADER_MAP[k.strip().lower()]: v.strip() for k, v in row.items()
                          if k and k.strip().lower() in HEADER_MAP}
                fields["source_file"] = sys.argv[2]
                print(upsert(fields))
    elif cmd == "done":
        src = p(sys.argv[2]) if not sys.argv[2].startswith("/") else __import__("pathlib").Path(sys.argv[2])
        dest = p("inbox", "processed", f"{today()}_{src.name}")
        shutil.move(str(src), dest)
        print(f"moved -> {dest.relative_to(p())}")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()

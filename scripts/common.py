"""Shared paths and CSV/YAML helpers for Trybe Ad Studio scripts.

STUDIO_ROOT env var overrides the project root (used by tests).
"""
from __future__ import annotations

import csv
import datetime as dt
import os
from pathlib import Path

import yaml


def root() -> Path:
    env = os.environ.get("STUDIO_ROOT")
    return Path(env).resolve() if env else Path(__file__).resolve().parents[1]


def p(*parts: str) -> Path:
    return root().joinpath(*parts)


LEDGER_COLUMNS = ["date", "category", "brand", "ad_id", "shot_id", "model",
                  "credits", "usd", "note", "status"]
LEDGER_CATEGORIES = {"runway_credits", "other_ai_tool", "subscription", "voice", "stock", "other"}

OPPORTUNITY_COLUMNS = [
    "opp_id", "brand", "program_name", "category", "brand_url", "payout_model",
    "commission_rate", "flat_fee_usd", "est_aov_usd", "ai_ok", "ai_ok_source",
    "ad_spend_evidence", "meta_active_ads", "samples_or_access", "runs_ai_or_animated", "packshot_quality",
    "category_fit", "compliance_risk", "est_gen_cost_usd", "score", "rationale",
    "stage", "source_file", "first_seen", "updated", "notes",
]
SUBMISSION_COLUMNS = [
    "ad_id", "opp_id", "brand", "concept", "format", "hook_type", "character_ids",
    "length_s", "model_mix", "status", "storyboard_required", "storyboard_approved", "max_used_product",
    "est_usd", "actual_usd", "qa_fail_count", "revision_count", "submitted_date",
    "decision", "decision_date", "rejection_reason", "rejected_for_ai", "feedback",
    "updated", "notes",
]
EARNINGS_COLUMNS = ["date", "payer", "brand", "ad_id", "program_type", "type",
                    "amount_usd", "source_file", "note"]


def today() -> str:
    return dt.date.today().isoformat()


def load_yaml(path: Path) -> dict:
    with open(path) as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict):
        raise ValueError(f"{path} is empty or not a mapping")
    return data


def read_csv(path: Path, required: bool = True) -> list[dict]:
    if not path.exists():
        if required:
            raise FileNotFoundError(path)
        return []
    with open(path, newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            raise ValueError(f"{path} has no header row")
        return list(reader)


def write_csv(path: Path, rows: list[dict], columns: list[str]) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in columns})
    os.replace(tmp, path)


def append_csv(path: Path, row: dict, columns: list[str]) -> None:
    if not path.exists():
        raise FileNotFoundError(path)
    with open(path, "a", newline="") as f:
        csv.DictWriter(f, fieldnames=columns, extrasaction="ignore").writerow(
            {c: row.get(c, "") for c in columns})


def fnum(x, default: float = 0.0) -> float:
    if x is None:
        return default
    try:
        return float(x) if str(x).strip() != "" else default
    except (TypeError, ValueError):
        return default

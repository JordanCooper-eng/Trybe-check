#!/usr/bin/env python3
"""PreToolUse budget guard for paid generation tools.

Reads the hook payload (JSON) on stdin. For paid Runway/AI tool calls it:
  1. skips read-only tools (status, list, balance...) without logging,
  2. estimates cost from model + duration/images/text via config/pricing.yaml,
  3. checks data/ledger.csv against caps in config/budget.yaml,
  4. checks the active job (data/active_job.json) is at an approved pipeline stage,
  5. denies (exit 2) / asks (JSON) / allows and logs a PENDING ledger row.
It also blocks Bash calls that would hit paid AI APIs directly, bypassing this guard.

Fails closed: any error -> exit 2 (block). settings.json also sets onFailure: block.
Secrets: never reads .env and never prints tool inputs verbatim.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

CODE_ROOT = Path(__file__).resolve().parents[2]
ROOT = Path(os.environ.get("STUDIO_ROOT") or CODE_ROOT)  # data/config root (tests override)
sys.path.insert(0, str(CODE_ROOT / "scripts"))


def block(reason: str) -> None:
    print(f"BUDGET GUARD BLOCKED: {reason}", file=sys.stderr)
    sys.exit(2)


def emit(decision: str, reason: str) -> None:
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": decision,
        "permissionDecisionReason": f"[budget_guard] {reason}",
    }}))
    sys.exit(0)


def short_name(tool_name: str) -> tuple[str, str]:
    """mcp__runway__runway_generateVideo -> ('runway', 'runway_generateVideo')."""
    if tool_name.startswith("mcp__"):
        parts = tool_name.split("__", 2)
        return parts[1], parts[2] if len(parts) > 2 else ""
    return "", tool_name


def guard_bash(command: str, pricing: dict) -> None:
    for pat in pricing.get("blocked_bash_patterns", []) or []:
        if re.search(pat, command, re.I):
            block("Direct calls to paid AI APIs from Bash are not allowed. Use the Runway MCP "
                  "tools so this guard can estimate and log the cost. (matched pattern: " + pat + ")")
    sys.exit(0)


def main() -> None:
    global EstimateError, check_caps, estimate_credits, extract_params, resolve_model, totals
    global LEDGER_COLUMNS, append_csv, load_yaml, read_csv
    global model_spec
    from budget_core import (EstimateError, check_caps, estimate_credits,
                             extract_params, model_spec, resolve_model, totals)
    from common import LEDGER_COLUMNS, append_csv, load_yaml, read_csv
    raw = sys.stdin.read()
    payload = json.loads(raw)
    tool_name = payload.get("tool_name", "")
    tool_input = payload.get("tool_input") or {}

    pricing = load_yaml(ROOT / "config" / "pricing.yaml")

    if tool_name == "Bash":
        guard_bash(str(tool_input.get("command", "")), pricing)

    server, tool = short_name(tool_name)
    if tool in (pricing.get("readonly_tools") or []):
        sys.exit(0)  # read-only: never blocked, never logged
    for pat in pricing.get("readonly_tool_patterns", []) or []:
        if re.search(pat, tool, re.I):
            sys.exit(0)  # read-only: never blocked, never logged

    # Hosted Runway MCP (and any Runway server except the legacy `runway` name): allowlist only.
    priced = pricing.get("priced_tools") or {}
    legacy = server in ("runway", "runway-dev-mcp")
    free_cast = tool in (pricing.get("free_tools_require_cast_job") or [])
    if not legacy and tool not in priced and not free_cast:
        block(f"Runway tool '{tool}' is not on the priced_tools allowlist in config/pricing.yaml, so its "
              "cost can't be controlled. Ask Max before adding it.")

    budget = load_yaml(ROOT / "config" / "budget.yaml")
    ledger_path = ROOT / "data" / "ledger.csv"
    ledger = read_csv(ledger_path)  # raises if missing -> fail closed

    job_path = ROOT / "data" / "active_job.json"
    if not job_path.exists():
        block("No active job. Run `python3 scripts/ledger.py set-active --brand B --ad-id A --shot-id S` "
              "before any paid generation so the cost is attributed.")
    job = json.loads(job_path.read_text())
    brand, ad_id, shot_id = job.get("brand", ""), job.get("ad_id", ""), job.get("shot_id", "")
    kind = job.get("kind", "ad")
    if not brand or not ad_id:
        block("active_job.json is missing brand or ad_id.")

    if free_cast:
        if kind != "cast" or not (ROOT / "cast" / ad_id).exists():
            block(f"'{tool}' saves a character to Max's Runway account. Set an active cast job for an "
                  "approved character first (set-active --kind cast --ad-id char-...).")
        sys.exit(0)  # free per Runway: nothing to log

    params = extract_params(tool_input)
    try:
        rule = priced.get(tool) or {}
        if rule.get("force_model"):
            model = rule["default_model"]
        elif params.get("model"):
            model = str(params["model"])
        elif rule.get("default_model"):
            model = rule["default_model"]
        else:
            model = resolve_model(tool, params, pricing)
        credits = estimate_credits(model, params, pricing)
    except EstimateError as e:
        block(str(e))
    spec = model_spec(model, pricing)

    # Pipeline-stage gate: only generate for ads Max has approved.
    if kind == "ad":
        subs = {r["ad_id"]: r for r in read_csv(ROOT / "data" / "submissions.csv")}
        row = subs.get(ad_id)
        if row is None:
            block(f"Ad '{ad_id}' is not in data/submissions.csv.")
        allowed = budget.get("generation_allowed_statuses", [])
        if row.get("status") not in allowed:
            block(f"Ad '{ad_id}' is at status {row.get('status')}; generation needs one of {allowed} "
                  "(i.e. Max approved the plan).")
        if (spec.get("media") == "video" and str(row.get("storyboard_required")).lower() == "yes"
                and str(row.get("storyboard_approved")).lower() != "yes"):
            block(f"Ad '{ad_id}' needs Max to approve the storyboard contact sheet before any video generation.")
    elif kind == "cast":
        if not (ROOT / "cast" / ad_id).exists():
            block(f"Character folder cast/{ad_id}/ does not exist. Max must approve the character brief first.")
    else:
        block(f"Unknown job kind '{kind}'.")

    upc = float(pricing.get("usd_per_credit", 0.01))
    t = totals(ledger, brand, ad_id)
    decision = check_caps(credits, t, budget, upc, kind=kind)
    if decision.decision == "deny":
        block(decision.reason)

    append_csv(ledger_path, {
        "date": dt.date.today().isoformat(), "category": spec.get("ledger_category", "runway_credits"),
        "brand": brand, "ad_id": ad_id, "shot_id": shot_id, "model": model,
        "credits": f"{credits:.2f}", "usd": f"{credits * upc:.2f}",
        "note": f"auto-estimate by budget_guard; tool={server}/{tool}", "status": "pending",
    }, LEDGER_COLUMNS)

    if decision.decision == "ask":
        emit("ask", decision.reason)
    sys.exit(0)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:  # fail closed on anything unexpected
        block(f"Guard error ({type(e).__name__}: {e}). Failing closed. Check config/pricing.yaml, "
              "config/budget.yaml, data/ledger.csv and data/submissions.csv.")

#!/usr/bin/env python3
"""PreToolUse guard for the Runway MCP connectors.

Rules:
  * Read-only Runway tools are allowed (normal permission prompts still apply).
  * Reference-image tools (generate_image, upscale_image, remove_image_background,
    create_character) are allowed until the estimated spend reaches
    `reference_budget_usd` in runway-guard.json ($10 by default).
  * Ad tools (create_ad, localize_ad, ...) are blocked until a person sets
    `juno_approved: true` AND gives a non-zero `ad_budget_usd`.
  * Every other Runway tool (video, audio, 3D, deletes, ...) is blocked.
  * Anything unexpected (bad config, unknown tool, crash) blocks: it fails closed.

Spend is an ESTIMATE: each allowed call reserves its `estimated_cost_usd` in
.runway/ledger.jsonl before it runs. Check real usage with show_plans_and_credits.
"""
import fcntl
import json
import os
import sys
import time
from pathlib import Path

PREFIXES = ("mcp__Runway_MCP__", "mcp__runway-dev__")

READ_ONLY = {
    # Runway_MCP
    "whoami", "list_workspaces", "list_characters", "list_recent", "list_brand_kits",
    "get_brand_kit", "get_task", "get_skill", "show_plans_and_credits", "show_agent_run",
    "get_agent_run", "list_workflows", "get_workflow", "search_voices",
    "validate_workflow_graph", "view_3d_model", "init_upload", "complete_upload",
    "cancel_agent_run",  # stopping a run only ever reduces spend
    # runway-dev
    "get_credit_balance", "list_models", "list_projects", "list_avatars", "get_avatar",
    "get_task_routing", "list_model_routers", "get_model_router",
    "list_avatar_knowledge_documents", "get_avatar_knowledge_document",
    "get_workflows_setup_guide",
}
REFERENCE = {"generate_image", "upscale_image", "remove_image_background", "create_character"}
AD = {"create_ad", "localize_ad", "message_agent_run", "answer_agent_run"}
COUNT_KEYS = ("count", "num_images", "numImages", "n", "variations")


def project_dir() -> Path:
    env = os.environ.get("CLAUDE_PROJECT_DIR")
    return Path(env) if env else Path(__file__).resolve().parents[2]


def deny(reason: str) -> None:
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": f"Runway guard: {reason}",
    }}))
    sys.exit(0)


def call_count(tool_input: dict) -> int:
    for key in COUNT_KEYS:
        value = tool_input.get(key)
        if isinstance(value, (int, float)) and value >= 1:
            return int(value)
    return 1


def spent(ledger: Path, bucket: str) -> float:
    if not ledger.exists():
        return 0.0
    total = 0.0
    for line in ledger.read_text().splitlines():
        if line.strip():
            entry = json.loads(line)
            if entry.get("bucket") == bucket:
                total += float(entry["usd"])
    return total


def charge(root: Path, bucket: str, budget: float, tool: str, cost: float) -> None:
    ledger_dir = root / ".runway"
    ledger_dir.mkdir(exist_ok=True)
    ledger = ledger_dir / "ledger.jsonl"
    with open(ledger_dir / ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        already = spent(ledger, bucket)
        if already + cost > budget + 1e-9:
            deny(f"{tool} (est. ${cost:.2f}) would take {bucket} spend to "
                 f"${already + cost:.2f}, over the ${budget:.2f} cap. "
                 f"${already:.2f} already used. Ask the person before raising the cap.")
        with open(ledger, "a") as f:
            f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                "bucket": bucket, "tool": tool, "usd": cost}) + "\n")


def main() -> None:
    event = json.load(sys.stdin)
    full_name = event.get("tool_name", "")
    prefix = next((p for p in PREFIXES if full_name.startswith(p)), None)
    if prefix is None:
        sys.exit(0)  # not a Runway tool: no opinion
    tool = full_name[len(prefix):]
    tool_input = event.get("tool_input") or {}

    if tool in READ_ONLY:
        sys.exit(0)

    root = project_dir()
    config = json.loads((root / "runway-guard.json").read_text())
    costs = config["estimated_cost_usd"]

    if tool in REFERENCE:
        cost = float(costs[tool]) * call_count(tool_input)
        charge(root, "reference", float(config["reference_budget_usd"]), tool, cost)
        sys.exit(0)

    if tool in AD:
        if config.get("juno_approved") is not True:
            deny(f"{tool} is blocked until the person has reviewed Juno's reference "
                 "images and set juno_approved to true in runway-guard.json.")
        cost = float(costs[tool])
        charge(root, "ad", float(config.get("ad_budget_usd", 0)), tool, cost)
        sys.exit(0)

    deny(f"{tool} is not on the allowed list. Ask the person before adding it.")


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as exc:  # fail closed
        deny(f"guard error, blocking to be safe: {exc!r}")

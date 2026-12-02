"""Unit tests for .claude/hooks/budget_guard.py. Run: python3 -m pytest -q tests/"""
from __future__ import annotations

import csv
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
GUARD = REPO / ".claude" / "hooks" / "budget_guard.py"
sys.path.insert(0, str(REPO / "scripts"))
from common import LEDGER_COLUMNS, SUBMISSION_COLUMNS  # noqa: E402

MONTH = dt.date.today().strftime("%Y-%m")
TODAY = dt.date.today().isoformat()


@pytest.fixture
def studio(tmp_path):
    shutil.copytree(REPO / "config", tmp_path / "config")
    (tmp_path / "data").mkdir()
    (tmp_path / "cast" / "char-test").mkdir(parents=True)
    with open(tmp_path / "data" / "ledger.csv", "w", newline="") as f:
        csv.DictWriter(f, LEDGER_COLUMNS).writeheader()
    with open(tmp_path / "data" / "submissions.csv", "w", newline="") as f:
        w = csv.DictWriter(f, SUBMISSION_COLUMNS, extrasaction="ignore")
        w.writeheader()
        w.writerow({"ad_id": "ad1", "brand": "acme", "status": "MAX_APPROVED_PLAN",
                    "storyboard_required": "no"})
        w.writerow({"ad_id": "ad_unapproved", "brand": "acme", "status": "SCRIPTED"})
        w.writerow({"ad_id": "ad_sb", "brand": "acme", "status": "MAX_APPROVED_PLAN",
                    "storyboard_required": "yes", "storyboard_approved": "no"})
    set_job(tmp_path, "acme", "ad1")
    return tmp_path


def set_job(root, brand, ad_id, kind="ad"):
    (root / "data" / "active_job.json").write_text(
        json.dumps({"brand": brand, "ad_id": ad_id, "shot_id": "s1", "kind": kind}))


def add_ledger(root, **row):
    base = {"date": TODAY, "category": "runway_credits", "brand": "", "ad_id": "", "shot_id": "",
            "model": "", "credits": "", "usd": "", "note": "fixture", "status": "actual"}
    base.update(row)
    with open(root / "data" / "ledger.csv", "a", newline="") as f:
        csv.DictWriter(f, LEDGER_COLUMNS).writerow(base)


def run(root, tool_name, tool_input):
    env = dict(os.environ, STUDIO_ROOT=str(root))
    payload = {"hook_event_name": "PreToolUse", "tool_name": tool_name, "tool_input": tool_input}
    r = subprocess.run([sys.executable, str(GUARD)], input=json.dumps(payload),
                       capture_output=True, text=True, env=env, timeout=30)
    decision = "allow"
    if r.returncode == 2:
        decision = "deny"
    elif r.returncode == 0 and r.stdout.strip():
        decision = json.loads(r.stdout)["hookSpecificOutput"]["permissionDecision"]
    elif r.returncode != 0:
        decision = f"error:{r.returncode}"
    return decision, r


def ledger_rows(root):
    with open(root / "data" / "ledger.csv") as f:
        return list(csv.DictReader(f))


VIDEO = ("mcp__runway__runway_generateVideo", {"model": "gen4_turbo", "duration": 5, "ratio": "720:1280"})


# --- the three required cases ---------------------------------------------------------

def test_under_cap_allowed_and_logs_pending(studio):
    d, r = run(studio, *VIDEO)
    assert d == "allow", r.stderr
    rows = ledger_rows(studio)
    assert len(rows) == 1 and rows[0]["status"] == "pending"
    assert float(rows[0]["credits"]) == 25.0 and rows[0]["ad_id"] == "ad1"


def test_over_monthly_cap_blocked(studio):
    add_ledger(studio, credits="9490", usd="94.90", brand="other", ad_id="old")  # 9,490 of 9,500 used
    d, r = run(studio, *VIDEO)  # +25 credits -> over
    assert d == "deny"
    assert "Monthly credit cap" in r.stderr
    assert len(ledger_rows(studio)) == 1  # nothing logged when blocked


def test_missing_ledger_blocked(studio):
    (studio / "data" / "ledger.csv").unlink()
    d, r = run(studio, *VIDEO)
    assert d == "deny"
    assert "Failing closed" in r.stderr


# --- additional guarantees ------------------------------------------------------------

def test_readonly_tool_not_blocked_even_without_ledger(studio):
    (studio / "data" / "ledger.csv").unlink()
    for name in ("mcp__runway__runway_getTask", "mcp__runway__list_models",
                 "mcp__runway-dev-mcp__get_credit_balance"):
        d, r = run(studio, name, {"taskId": "x"})
        assert d == "allow", (name, r.stderr)


def test_cash_cap_blocks(studio):
    add_ledger(studio, category="subscription", usd="151", note="over")
    d, r = run(studio, *VIDEO)
    assert d == "deny" and "cash cap" in r.stderr


def test_per_ad_cap_blocks(studio):
    add_ledger(studio, credits="2490", usd="24.90", brand="acme", ad_id="ad1")
    d, r = run(studio, *VIDEO)
    assert d == "deny" and "Per-ad cap" in r.stderr


def test_per_brand_cap_blocks(studio):
    add_ledger(studio, credits="5990", usd="59.90", brand="acme", ad_id="other_ad")
    d, r = run(studio, *VIDEO)
    assert d == "deny" and "Per-brand" in r.stderr


def test_reserve_asks(studio):
    add_ledger(studio, credits="7600", usd="76.00", brand="other", ad_id="old")  # 80% of 9,500
    d, r = run(studio, *VIDEO)
    assert d == "ask"


def test_unknown_model_blocked(studio):
    d, r = run(studio, "mcp__runway__runway_generateVideo", {"model": "mystery_v9", "duration": 5})
    assert d == "deny" and "pricing.yaml" in r.stderr


def test_unverified_price_blocked(studio):
    d, r = run(studio, "mcp__runway__create_voice", {"model": "eleven_ttv_v3", "prompt": "warm alto voice, mid-30s"})
    assert d == "deny" and "unverified" in r.stderr


def test_missing_duration_blocked(studio):
    d, r = run(studio, "mcp__runway__runway_generateVideo", {"model": "gen4.5"})
    assert d == "deny"


def test_unapproved_ad_blocked(studio):
    set_job(studio, "acme", "ad_unapproved")
    d, r = run(studio, *VIDEO)
    assert d == "deny" and "SCRIPTED" in r.stderr


def test_storyboard_required_blocks_video_not_stills(studio):
    set_job(studio, "acme", "ad_sb")
    d, r = run(studio, *VIDEO)
    assert d == "deny" and "storyboard" in r.stderr
    d, r = run(studio, "mcp__runway__runway_generateImage", {"model": "gen4_image_turbo"})
    assert d == "allow", r.stderr


def test_no_active_job_blocked(studio):
    (studio / "data" / "active_job.json").unlink()
    d, r = run(studio, *VIDEO)
    assert d == "deny" and "No active job" in r.stderr


def test_veo_audio_priced_conservatively(studio):
    d, _ = run(studio, "mcp__runway__runway_generateVideo", {"model": "veo3.1_fast", "duration": 6})
    assert d == "allow"
    assert float(ledger_rows(studio)[-1]["credits"]) == 90.0  # 6s x 15 (audio assumed on)


def test_bash_direct_api_blocked_and_normal_bash_allowed(studio):
    d, _ = run(studio, "Bash", {"command": "curl -X POST https://api.dev.runwayml.com/v1/image_to_video"})
    assert d == "deny"
    d, _ = run(studio, "Bash", {"command": "ffprobe -v error final.mp4"})
    assert d == "allow"


def test_malformed_payload_fails_closed(studio):
    env = dict(os.environ, STUDIO_ROOT=str(studio))
    r = subprocess.run([sys.executable, str(GUARD)], input="not json", capture_output=True, text=True, env=env)
    assert r.returncode == 2

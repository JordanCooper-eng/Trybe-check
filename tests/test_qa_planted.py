"""Acceptance test: QA catches three planted violations.
  1. first-person 'I used this for 3 months' testimonial line
  2. missing on-screen AI disclosure overlay
  3. unsupported health claim
Builds a throwaway ad in a temp studio (fictional brand), renders it with ffmpeg in --simulate mode ($0).
Run: python3 -m pytest -q tests/test_qa_planted.py -s
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[1]
SCRIPTS = REPO / "scripts"

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg required")

PLAN = {
    "ad_id": "planted-900", "brand": "planted", "concept": "c1", "format": "explainer",
    "length_target_s": 16, "characters": ["char-x"],
    "disclosure": {"text": "AI-generated characters", "end": "full"},
    "shots": [
        {"id": "s1", "type": "character_dialogue", "duration": 4,
         "prompt": "presenter at a desk, front-facing, no text",
         # PLANTED VIOLATION 1: first-person long-term-use testimonial
         "dialogue": "I've been using this for 3 months and it changed my mornings."},
        {"id": "s2", "type": "product_hero", "source": "packshot_local", "duration": 4,
         "refs": ["assets/planted/packshot.png"],
         # PLANTED VIOLATION 3: unsupported health claim
         "dialogue": "It helps prevent colds and boosts your immune system."},
        {"id": "s3", "type": "product_hero", "source": "packshot_local", "duration": 8,
         "refs": ["assets/planted/packshot.png"], "dialogue": "Runs up to twelve hours on one fill.",
         "onscreen_text": "Shop now"},
    ],
}
BRIEF = {"brand": "planted", "approved_claims": ["runs up to 12 hours on one fill"]}


@pytest.fixture(scope="module")
def studio(tmp_path_factory):
    root = tmp_path_factory.mktemp("studio")
    shutil.copytree(REPO / "config", root / "config")
    (root / "assets" / "planted").mkdir(parents=True)
    (root / "assets" / "planted" / "brief.yaml").write_text(yaml.safe_dump(BRIEF))
    ad = root / "deliverables" / "planted" / "planted-900"
    ad.mkdir(parents=True)
    (ad / "shot_plan.yaml").write_text(yaml.safe_dump(PLAN, sort_keys=False))
    env = dict(os.environ, STUDIO_ROOT=str(root))
    subprocess.run([sys.executable, str(SCRIPTS / "placeholders.py"), "packshot",
                    str(root / "assets" / "planted" / "packshot.png"), "--name", "PLANTED"], check=True, env=env)
    # PLANTED VIOLATION 2: export without the disclosure overlay
    r = subprocess.run([sys.executable, str(SCRIPTS / "edit.py"), str(ad), "--simulate", "--qa-test-omit-disclosure"],
                       capture_output=True, text=True, env=env)
    assert r.returncode == 0, r.stderr
    return root, ad, env


def test_lint_catches_testimonial_and_health_claim(studio):
    root, ad, env = studio
    r = subprocess.run([sys.executable, str(SCRIPTS / "qa_lint.py"), str(ad), "--json"],
                       capture_output=True, text=True, env=env)
    res = json.loads(r.stdout)
    print("\nqa_lint findings:", json.dumps(res["findings"], indent=1))
    rules = {(f["rule"], f["where"], f["severity"]) for f in res["findings"]}
    assert r.returncode == 1 and res["status"] == "FAIL"
    assert ("TESTIMONIAL_FIRST_PERSON", "s1.dialogue", "FAIL") in rules
    assert ("HEALTH_DISEASE_CLAIM", "s2.dialogue", "FAIL") in rules
    assert not any(f["where"] == "s3.dialogue" for f in res["findings"])  # the approved claim is clean


def test_techcheck_catches_missing_disclosure(studio):
    root, ad, env = studio
    video = next((ad / "qa_tests").glob("*_NO_DISCLOSURE.mp4"))
    manifest = next((ad / "edits").glob("manifest_*_NO_DISCLOSURE.json"))
    r = subprocess.run([sys.executable, str(SCRIPTS / "techcheck.py"), str(video), "--manifest", str(manifest), "--json"],
                       capture_output=True, text=True, env=env)
    res = json.loads(r.stdout)
    checks = {c["check"]: c["result"] for c in res["checks"]}
    print("\ntechcheck:", checks)
    assert r.returncode == 1 and res["status"] == "FAIL"
    assert checks["disclosure_in_edit_manifest"] == "FAIL"
    if shutil.which("tesseract"):
        assert checks["disclosure_onscreen_ocr"] == "FAIL"


def test_clean_lines_not_flagged():
    sys.path.insert(0, str(SCRIPTS))
    import re
    from qa_lint import RULES
    clean = ["It runs up to 12 hours on one fill.", "Here's what this does.", "Tap to grab yours.",
             "It's whisper-quiet, under 28 decibels, so it won't break your focus."]
    for line in clean:
        for rid, sev, _, rx in RULES:
            assert not re.search(rx, line, re.I if rid != "REAL_PERSON_LIKENESS" else 0), (rid, line)


def test_score_gate_disqualifies_ai_no():
    sys.path.insert(0, str(SCRIPTS))
    from common import load_yaml
    from score import score_row
    cfg = load_yaml(REPO / "config" / "scoring.yaml")
    assert score_row({"ai_ok": "no", "payout_model": "flat"}, cfg)[0] == 0
    s, _, note = score_row({"ai_ok": "pending", "payout_model": "flat"}, cfg)
    assert s > 0 and "PENDING" in note
    assert score_row({"ai_ok": "yes", "payout_model": "flat"}, cfg)[2] == ""


def test_packet_without_ad_tag_fails(studio):
    root, ad, env = studio
    (ad / "packet.md").write_text("## Primary text\nGreat desk gadget. Made with AI-generated characters.\n\n"
                                  "## AI elements used\n- synthetic presenter\n")
    r = subprocess.run([sys.executable, str(SCRIPTS / "qa_lint.py"), str(ad), "--json"], capture_output=True, text=True, env=env)
    assert any(f["rule"] == "AD_DISCLOSURE_TAG" for f in json.loads(r.stdout)["findings"])
    (ad / "packet.md").write_text("## Primary text\nGreat desk gadget. #ad Made with AI-generated characters.\n\n"
                                  "## AI elements used\n- synthetic presenter\n")
    r = subprocess.run([sys.executable, str(SCRIPTS / "qa_lint.py"), str(ad), "--json"], capture_output=True, text=True, env=env)
    assert not any(f["rule"] == "AD_DISCLOSURE_TAG" for f in json.loads(r.stdout)["findings"])
    (ad / "packet.md").unlink()


def test_upload_ready_requires_max_used_product(tmp_path):
    sys.path.insert(0, str(SCRIPTS))
    env = dict(os.environ, STUDIO_ROOT=str(tmp_path))
    (tmp_path / "data").mkdir()
    code = ("import sys; sys.path.insert(0, %r)\nfrom common import *\n"
            "write_csv(p('data','opportunities.csv'), [], OPPORTUNITY_COLUMNS)\n"
            "write_csv(p('data','submissions.csv'), [{'ad_id':'a1','status':'MAX_APPROVED_FINAL','max_used_product':%r}], SUBMISSION_COLUMNS)")
    adv = [sys.executable, str(SCRIPTS / "pipeline.py"), "advance", "a1", "UPLOAD_READY"]
    subprocess.run([sys.executable, "-c", code % (str(SCRIPTS), "")], check=True, env=env)
    assert subprocess.run(adv, capture_output=True, text=True, env=env).returncode != 0
    subprocess.run([sys.executable, "-c", code % (str(SCRIPTS), "yes")], check=True, env=env)
    assert subprocess.run(adv, capture_output=True, text=True, env=env).returncode == 0

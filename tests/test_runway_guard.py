import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
GUARD = REPO / ".claude" / "hooks" / "runway_guard.py"


class RunwayGuardTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        shutil.copy(REPO / "runway-guard.json", self.dir / "runway-guard.json")

    def tearDown(self):
        shutil.rmtree(self.dir)

    def set_config(self, **changes):
        path = self.dir / "runway-guard.json"
        config = json.loads(path.read_text())
        config.update(changes)
        path.write_text(json.dumps(config))

    def run_guard(self, tool, tool_input=None):
        env = dict(os.environ, CLAUDE_PROJECT_DIR=str(self.dir))
        result = subprocess.run(
            [sys.executable, str(GUARD)],
            input=json.dumps({"tool_name": tool, "tool_input": tool_input or {}}),
            capture_output=True, text=True, env=env,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        if not result.stdout.strip():
            return "allow", ""
        out = json.loads(result.stdout)["hookSpecificOutput"]
        return out["permissionDecision"], out["permissionDecisionReason"]

    def test_non_runway_tool_ignored(self):
        self.assertEqual(self.run_guard("Bash")[0], "allow")

    def test_read_only_allowed(self):
        self.assertEqual(self.run_guard("mcp__Runway_MCP__show_plans_and_credits")[0], "allow")
        self.assertEqual(self.run_guard("mcp__runway-dev__get_credit_balance")[0], "allow")

    def test_images_capped_at_ten_dollars(self):
        for _ in range(20):  # 20 x $0.50 = $10
            self.assertEqual(self.run_guard("mcp__Runway_MCP__generate_image")[0], "allow")
        decision, reason = self.run_guard("mcp__Runway_MCP__generate_image")
        self.assertEqual(decision, "deny")
        self.assertIn("$10.00 cap", reason)

    def test_image_count_multiplies_cost(self):
        self.assertEqual(self.run_guard("mcp__Runway_MCP__generate_image", {"count": 19})[0], "allow")
        self.assertEqual(self.run_guard("mcp__Runway_MCP__generate_image", {"count": 2})[0], "deny")
        self.assertEqual(self.run_guard("mcp__Runway_MCP__generate_image")[0], "allow")

    def test_ads_blocked_until_juno_approved(self):
        self.set_config(juno_approved=False, ad_budget_usd=50)
        decision, reason = self.run_guard("mcp__Runway_MCP__create_ad")
        self.assertEqual(decision, "deny")
        self.assertIn("juno_approved", reason)

    def test_ads_need_budget_even_when_approved(self):
        self.set_config(juno_approved=True, ad_budget_usd=0)
        self.assertEqual(self.run_guard("mcp__Runway_MCP__create_ad")[0], "deny")
        self.set_config(juno_approved=True, ad_budget_usd=5)
        self.assertEqual(self.run_guard("mcp__Runway_MCP__create_ad")[0], "allow")
        self.assertEqual(self.run_guard("mcp__Runway_MCP__create_ad")[0], "deny")

    def test_other_tools_blocked(self):
        for tool in ("generate_video", "generate_speech", "delete_avatar"):
            prefix = "mcp__runway-dev__" if tool == "delete_avatar" else "mcp__Runway_MCP__"
            self.assertEqual(self.run_guard(prefix + tool)[0], "deny", tool)

    def test_fails_closed_on_bad_config(self):
        (self.dir / "runway-guard.json").write_text("not json")
        decision, reason = self.run_guard("mcp__Runway_MCP__generate_image")
        self.assertEqual(decision, "deny")
        self.assertIn("guard error", reason)


if __name__ == "__main__":
    unittest.main()

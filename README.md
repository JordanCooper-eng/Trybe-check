# Trybe Ad Studio

A Claude Code project that runs a small AI-video-ad business on **Trybe**. Agents scout programs, check that each brand
accepts AI, write and cost the ads, produce them with Runway, QA them against FTC and Meta rules, and build upload packets.
**You** approve the gates, upload in the Trybe app and send the messages. Nobody films; every person on screen is a
disclosed AI character.

## One-time setup
1. **Tools**: `ffmpeg`, `ffprobe`, Python 3.11+ with `pip install pyyaml pillow pytest`. Optional but recommended:
   `tesseract` (OCR check of the disclosure), `faster-whisper` (captions from audio), `espeak-ng` (dry-run voice only).
   macOS: `brew install ffmpeg tesseract espeak-ng && pip3 install pyyaml pillow pytest faster-whisper`.
2. **Runway (hosted MCP, Max plan)**: `claude mcp add --transport http runway https://mcp.runwayml.com/mcp`, then
   run `/mcp` in Claude Code and sign in. The hosted connector shows up as **`Runway_MCP`** (tools `mcp__Runway_MCP__*`). The budget hook matches any MCP server with "runway" in its name; only the four tools in `priced_tools` (pricing.yaml) can spend credits.
3. **Map the real tool names**: in Claude Code, ask "list the runway MCP tools and their input fields". Then update
   `readonly_tool_patterns` and `tool_defaults` in `config/pricing.yaml` so status calls pass and generation calls are priced.
4. **Verify prices**: compare each model's in-app credit cost (Max plan) with `config/pricing.yaml` and set `verified:`.
   The hosted connector has no voice design; characters use Runway's stock preset voices (never clones).
5. **Ask Trybe support** the 8 questions in `playbook/trybe-ai-policy.md` and paste the answer there.
6. `python3 -m pytest -q tests/`: all tests should pass.

## Daily use (in Claude Code, from this folder)
| When | Command |
|---|---|
| Every day | `/status`: what needs you, pipeline, budget, earnings |
| New programs in the app | screenshot or export into `inbox/`, then `/scout` → pick from the shortlist |
| Characters | `/cast starter` (approve the proposals, then the reference sheets) |
| Per ad | `/new-ad <brand>` → approve → `/produce <ad-id>` → `/qa <ad-id>` → approve final → `/packet <ad-id>` → upload in app → `/log-submission <ad-id>` |
| Brand feedback | `/log-submission <ad-id> revision "…"` → `/revise <ad-id> "…"` |
| Payouts | earnings screenshot/CSV into `inbox/` → `/log-earnings` |
| Money | `/budget` |
| Weekly | `/weekly-review` → 3 moves for next week |

## Guardrails you can rely on
- **Budget hook** (`.claude/hooks/budget_guard.py`) runs before every Runway MCP call and every Bash command. It prices
  the call, blocks anything over the caps ($150/mo cash incl. Runway $95; 9,500 credits; $25/ad; $60/brand/mo), asks you
  at 80%, blocks generation for ads you haven't approved, blocks direct API calls that would skip the hook, and **fails closed**.
  Agents can't edit the hook, `settings.json` or `config/budget.yaml`. **Only you change caps** (edit `budget.yaml` yourself).
- **Gates**: pipeline moves to MAX_SELECTED / JOINED / MAX_APPROVED_PLAN / MAX_APPROVED_FINAL / SUBMITTED need your explicit yes.
- **QA** (`scripts/qa_lint.py`, `techcheck.py`, `uniqueness.py`) catches fake testimonials, fake social proof, health and
  unsupported claims, missing disclosure (OCR), likeness prompts, generated product text, spec, loudness and safe-zone issues,
  and cross-brand reuse.
- `.env` holds keys (gitignored, unreadable by agents). The hosted Runway MCP uses OAuth, so you probably need none.

## Where things live
`CLAUDE.md` orchestrator + rules · `.claude/agents/` 8 subagents · `.claude/commands/` 12 commands · `config/` budget,
pricing, scoring, profile · `data/` opportunities, submissions, earnings, ledger · `cast/` characters ·
`deliverables/<brand>/<ad-id>/` everything per ad · `playbook/` policy, swipe file, hooks, learnings · `reports/` status, P&L,
weekly · `scripts/` helpers · `tests/` guard and QA tests. Dry-run outputs are in `reports/dryrun_2026-12-02/`.

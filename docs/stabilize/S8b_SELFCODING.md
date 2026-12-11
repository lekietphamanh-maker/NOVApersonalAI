# NOSA self-coding (S8b), proposal mode

Nova fixes her own code on the spare laptop and leaves you proposals in the Vault. In proposal mode nothing is merged,
promoted or pushed: you decide. Auto mode (a 1-day canary on your PC, then kept or restored) comes after S16.

## How a night goes

1. At 03:30 the laptop runs `nosa_selfcode.py` (up to 2 tasks, inside the daily budget: 6 runs, 180 minutes).
2. Tasks, in order: your requests, the Reviewer's findings marked safe, then errors from Nova's log (inside the newest
   backup). Log errors are **tainted** (their text can carry words from web pages or mail): they wait in
   `selfcoding\waiting.md` until you approve them.
3. Each task gets its own branch `nova-fix/<date>-<id>` in a throwaway git worktree. Claude Code (your plan) reads and
   edits files there; it can't run commands or use the web.
4. Nova commits the change with git hooks off and runs the judges, which self-coding can't edit:
   off-limits files and ask rules, the test lock, the Python and Node tests, record --check + Unslop for UI changes,
   and the brain (evaluate.py's 7 checks + golden conversations, no worse than before) for Python changes.
5. The proposal lands in `selfcoding\proposals\`, one line in `selfcoding\changelog.md`. A branch that passed is kept;
   one that failed is deleted.

## What you do

- **Ask for a fix:** add a line starting `- ` to `D:\NOVAvault\selfcoding\requests.md`.
- **Let a tainted task run:** copy its id from `waiting.md` into `approved.txt` (one id per line).
- **Review:** open the proposal `.md` (verdicts, what Claude Code said, the diff).
- **Keep one:** on the laptop, `git push origin nova-fix/<date>-<id>` and tell Claude Code (this repo's session)
  to bring it into main. Or just tell it the proposal's file name.
- **Drop one:** `git branch -D nova-fix/<date>-<id>` on the laptop.
- **After you pull new code on the laptop:** lock the tests again (`python nosa_vault.py lock . D:\NOVAvault`), or the
  test-lock judge refuses every change.

## Off-limits to self-coding

NOSA itself and its judges (`nosa_*.py`, `evaluate.py`, `scorecard.py`), `tests/`, `.github/`, `.claude/`,
`CLAUDE.md`, `guards/` (security guards and the approval queue), `secret_store.py`, `licenses/`, `trading.py`,
`shannon_runner.py`, `ui/core.js`, the Workplace files, secrets, and the code that applies the autopilot's deny and
confirm lists (`guards/desktop_rules.py`) inside shared files (`NEVER_ASK`, `_may_skip_asking`, `_why_ask`,
`execute_screen_tool`, `SCREEN_STEP_TOOLS`).

## Not yet

- Canary, promotion and auto-restore: auto mode, after S16.
- A separate desktop sandbox (Cua-style) for the judges: today they run as you on the spare laptop, which is the
  isolation. The writer can't run anything; the judges run the tests the change brings.

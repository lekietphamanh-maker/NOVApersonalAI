# NOSA self-coding (S8b), proposal mode

Nova fixes her own code on the spare laptop and leaves you proposals in the Vault. In proposal mode nothing is merged,
promoted or pushed: you decide. Auto mode (a 1-day canary on your PC, then kept or restored) comes after S16.

## How a night goes

1. At 05:00 the laptop runs `nosa_selfcode.py` (up to 2 tasks, inside the daily budget: 6 runs, 180 minutes).
2. Tasks, in order: your requests, the Reviewer's findings marked safe, then errors from Nova's log (inside the newest
   backup). Log errors are **tainted** (their text can carry words from web pages or mail): they wait in
   `selfcoding\waiting.md` until you approve them.
3. Each task gets a throwaway git worktree (detached, no branch yet). Claude Code (your plan) reads and edits files
   there; it can't run commands or use the web.
4. Nova stages the change, with nothing committed yet, and runs the judges, which self-coding can't edit:
   off-limits files and ask rules, the test lock, the Python and Node tests, record --check + Unslop for UI changes,
   and the brain (evaluate.py's 7 checks + golden conversations, no worse than before) for Python changes.
5. Then Nova commits the change (git hooks off) on `nova-fix/<date>-<id>`, whatever the verdict, and removes the
   worktree folder. **Nova never deletes a branch:** a rejected one stays so you can see what was tried. A task that
   changed nothing makes no branch. The proposal lands in `selfcoding\proposals\`, one line in
   `selfcoding\changelog.md`.

## What you do

- **Ask for a fix:** add a line starting `- ` to `D:\NOVAvault\selfcoding\requests.md`.
- **Let a tainted task run:** copy its id from `waiting.md` into `approved.txt` (one id per line).
- **Review:** open the proposal `.md` (verdicts, what Claude Code said, the diff).
- **Keep one:** on the laptop, `git push origin nova-fix/<date>-<id>` and tell Claude Code (this repo's session)
  to bring it into main. Or just tell it the proposal's file name.
- **Drop one (passed or rejected):** `git branch -D nova-fix/<date>-<id>` on the laptop. Rejected proposals print
  this line for their branch.
- **After you pull new code on the laptop:** lock the tests again (`python nosa_vault.py lock . D:\NOVAvault`), or the
  test-lock judge refuses every change. The lock reads CRLF and LF line endings as the same, so git's Windows line-ending
  conversion doesn't count as a changed test.

## Scheduling it (Part C)

On the laptop, from the Nova checkout, once:

    py -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt
    .venv\Scripts\python nosa_vault.py lock . D:\NOVAvault
    powershell -ExecutionPolicy Bypass -File scripts\nosa_schedule.ps1 -Vault D:\NOVAvault
    powershell -ExecutionPolicy Bypass -File scripts\nosa_selfcode_schedule.ps1 -Vault D:\NOVAvault -Model qwen3:8b

Both scripts use `.venv\Scripts\python.exe` and stop with a fix if pytest, Node or Claude Code is missing. The tasks
may start on battery (the Windows default refuses, which Task Scheduler reports as 0x800710E0). The 04:00 task is the
nightly checks plus the Reviewer every 3 days; the 05:00 task is self-coding. Both stay clear of the 02:30 NovaVault Local Integrity task. Logs: `nightly\runs.log` and
`selfcoding\runs.log` in the Vault.

## The trial (before the nightly schedule)

`nosa_trial.py` runs the real writer and the real judges on one fixture file and nothing else:

    python nosa_trial.py <trial checkout> <trial vault> <fixture.md> <expected.json>

- **One task:** made from the fixture. `requests.md`, the Reviewer's findings and Nova's log are not read.
- **One file:** Claude Code runs in an empty temporary folder holding only a copy of the fixture, with only the Read
  and Edit tools in the session (`--tools Read,Edit`), those two pre-approved for that file only, everything else
  refused without asking (`--permission-mode dontAsk`) and no MCP servers (`--strict-mcp-config`). Where Claude Code
  has `--restricted`, it's added too: your settings files (their hooks and allow rules) are ignored and the file tools
  stay inside the folder; the trial prints whether it was on. Nova checks
  afterwards that nothing else appeared in that folder and that the checkout and vault are unchanged
  (**containment**), and rejects the run if not. This is Claude Code's permission system plus Nova's check, not an
  OS sandbox; a separate Windows standard user for the trial is the optional OS-level layer. An older Claude Code
  without these flags is refused with "claude update".
- **In the diff:** the fixture is committed into the trial worktree as `nosa_trial/<name>`, then the writer's version is
  copied over it, so the judges and the proposal see an ordinary one-file diff.
- **Judges, in order:** scope (only `nosa_trial/<name>` changed; checked before anything runs), off-limits, test lock,
  expected lines (`expected.json`: a list of `{"line_id", "corrected"}`; those lines exact, every other line as before),
  then the Python and Node tests. Scope passing means the code the tests run is byte-for-byte the trial checkout's,
  which the trial vault's lock vouches for, with Nova's data folder empty and no API keys. The network isn't
  sandboxed.
- **Kept:** the result is committed on `nova-trial/<date-time>-<id>` whatever the verdict. The proposal and a changelog
  line go in the trial vault. The last line says whether the checkout, its lock and the vault's inputs were left
  unchanged.
- Use a trial checkout and a trial vault, never the live ones. It doesn't touch scheduled tasks.
- The tests judge needs pytest for the Python that runs the trial and Node on the PATH. The trial checks both first
  and stops before running Claude Code if either is missing. A venv in the trial folder keeps this off your system Python.

## Off-limits to self-coding

NOSA itself and its judges (`nosa_*.py`, `evaluate.py`, `scorecard.py`), `tests/`, `.github/`, `.claude/`,
`CLAUDE.md`, `guards/` (security guards and the approval queue), `secret_store.py`, `licenses/`, `trading.py`,
`shannon_runner.py`, `ui/core.js`, the Workplace files, secrets, and the code that applies the autopilot's deny and
confirm lists (`guards/desktop_rules.py`) inside shared files (`NEVER_ASK`, `_may_skip_asking`, `_why_ask`,
`execute_screen_tool`, `SCREEN_STEP_TOOLS`). Self-upgrades add how upgrades are asked for and approved:
`self_upgrade.py`, `upgrade_actions.py`, `ui/changes.js`, and the code that takes your answers (`_answer_out_loud`,
`_answer`, `_act_approve`, `pending_approval`, Telegram's `_button` and `offer_upgrade`); see SELF_UPGRADE.md.

## Not yet

- Canary, promotion and auto-restore: built as auto mode, see AUTO_MODE.md.
- A separate desktop sandbox (Cua-style) for the judges: today they run as you on the spare laptop, which is the
  isolation. The writer can't run anything; the judges run the tests the change brings.

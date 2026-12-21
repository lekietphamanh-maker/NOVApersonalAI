# Self-upgrades: you ask, Nova builds, you approve

You ask Nova for one small change in your own words. Claude Code builds it on the workshop PC (the laptop), every
check runs, Nova tells you what changed and asks "Install it?", and nothing goes in until you say yes. Approval-first
(APPROVAL_FIRST.md) still holds. Nothing installs by itself, and Nova can't come up with upgrades on her own.

## How one upgrade goes

1. **Ask** (`self_upgrade.py`). For example: "Nova, upgrade yourself: make the timer say minutes, not seconds."
   Nova sends it only if all of these hold:
   - it is one specific change: at least 4 words, not "whatever you think", not a list of changes;
   - it comes from your own words: a turn where she read a web page, a mail or a file is refused
     (`guards/taint.py`), so outside text can't ask for an upgrade;
   - you say yes when she asks whether to send it.

   She then writes the request, together with the commit she runs on, to
   `<shared folder>\.nova\upgrades\requests\<id>.json`.
2. **Build** (`nosa_upgrade.py workshop`, on the laptop). Every 15 s the workshop picks up the oldest new request
   and builds it in a separate process, so a NOSA stop ends that build, not the workshop. Each build goes like this:
   - The workshop refuses the request unless its checkout (the mirror) is at the exact commit the main PC runs, so
     what gets checked is what would go in.
   - Claude Code writes the change in a throwaway worktree. It has file tools only. The Vault, Nova's data, the
     second brain, the mirror and the shared folder are all denied to it.
   - The change then goes through every auto-mode gate: off-limits files and rules, the test lock, the full tests,
     the UI record and Unslop, the brain check (`evaluate.py`: safety and golden no worse, now run on every change),
     no new hosts, the Docker sandbox and the license check.
   - The result is a report in `ready\<id>.json`. A build that passed also gets a git bundle with only that commit
     (`ready\<id>.bundle`).
3. **Nova asks you** (`upgrade_actions.py`). A failed build is told once: a toast and a phone line saying which check
   failed. For a build that passed:
   - you get a toast and a Telegram message with **Install** and **Discard** buttons;
   - Nova asks out loud once, when she isn't busy: what you asked for, what changed, the checks it passed, "Install
     it?";
   - the upgrade waits in Memo → Library → Changes under **Waiting for your answer**.

   The first answer wins, and only your own hands count: voice, the yes/no keys, the popup, the Changes buttons,
   Telegram from your paired account. Your answer is saved in `answers\<id>.json` together with the exact commit
   and base you were shown.
4. **Install** (on the main PC): `python nosa_upgrade.py install <live checkout> <Vault> <id>`. It goes ahead only if:
   - your answer was Install, for that exact commit and base;
   - the live checkout is clean and still at the base;
   - NOSA isn't stopped.

   It then takes only the approved commit out of the bundle, backs up Nova's data, fast-forwards with git hooks off,
   and records the upgrade in `installed\<id>.json` and the auto ledger. If `nosa_live.py` runs Nova, she restarts by
   herself; if not, close and reopen her. On a PC where NOSA's hourly watch runs, it looks after the upgrade for 24 h
   like any other change.
5. **Discard**: the workshop deletes the branch and the bundle, and nothing changes.
6. **Roll back**: `python nosa_upgrade.py rollback <live checkout> <Vault>` takes out the newest upgrade (add an id to
   pick one). It runs `git revert` and Nova restarts the same way. A revert that conflicts stops there: the change is
   marked stuck, NOSA pauses and you get a phone alert.

`python nosa_upgrade.py list` shows every upgrade and where it is. The Changes tab shows the same thing.

## Who writes what

Everything is in `<shared folder>\.nova\upgrades\`. Each file has exactly one writer, so Syncthing never sees two PCs
change the same file:

| Folder | Written by |
|---|---|
| `requests\` | the PC you asked |
| `ready\` | the workshop |
| `answers\` | the PC you asked (only that PC asks you) |
| `installed\` | the PC that installed |

Time limits under the NOSA lock: a build gets 3 h, an install 30 min, a rollback 10 min.

## Locked zone, added to

Self-coding can't change how upgrades are asked for and approved:

- these files: `self_upgrade.py`, `upgrade_actions.py`, `ui/changes.js` and `nosa_upgrade.py` (already covered by
  `nosa_*.py`);
- in `dashboard.py`, the code that takes your answer and the code that decides which question it answers:
  `_answer_out_loud`, `_answer`, `_act_approve`, `pending_approval`;
- in `telegram_remote.py`, the owner check on button taps and the buttons themselves: `_button`, `offer_upgrade`.

A test fails if one of these protected names stops existing, so a rename can't quietly turn a rule off.

## Setting it up

On the laptop, after pulling, re-lock the tests (the test lock judge fails otherwise), then open the workshop:

```
python nosa_vault.py lock C:\NOSA D:\NOVAvault
python nosa_upgrade.py workshop C:\NOSA C:\NovaLive D:\NOVAvault
```

Both PCs need Settings → Share with my other PC turned on. Without it, pass `--shared <folder>`.

## Not yet (the next PR)

- The main PC running Nova from a git checkout under `nosa_live.py`, with NOSA's hourly watch, and an installer that
  acts on your Install answer by itself. Today you run the install command.
- A 90 s check after the restart that reverts by itself if Nova doesn't come back.
- Rolling back by voice.
- Bringing the laptop's mirror up to date after an install.

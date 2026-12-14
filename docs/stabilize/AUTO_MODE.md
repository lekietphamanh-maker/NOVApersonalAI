# NOSA auto mode

Nova changes her own code without asking first; NOSA is the failsafe. It builds on proposal mode
(S8b_SELFCODING.md): the same writer, branches and judges, plus a few more gates and a way back.

## Two checkouts on the laptop

- **NOSA checkout**: the clone you pull. NOSA, the judges and the writer's limits run from it. Auto mode never
  changes it, so a change can't loosen the rules it is judged by.
- **Live checkout**: a second clone. Nova runs from it (`nosa_live.py`) and auto changes land in it.

Nothing is pushed or released. The main PC keeps the installed build from GitHub Releases.

## How a change goes in

1. **Work** (`nosa_finder.py`): your `requests.md`, the Reviewer's safe findings, Nova's log errors, failure notes
   (short notes of requests Nova got wrong, from `failure_notes.py`), security advisories for pinned packages
   (OSV), and IWT requests you queued from Faba.
2. **Source**: when the work points at a repo, NOSA fetches it. MIT, Apache, BSD, ISC, 0BSD or Unlicense: the
   writer sees the code. GPL, AGPL, no license or a social post: the writer sees the README only (ideas).
3. **Write**: Claude Code on a branch from the live HEAD, in a throwaway worktree.
4. **Gates** (all must pass): the proposal-mode judges (off-limits, test lock, tests, UI record + Unslop, brain
   safety, golden no worse), no new network hosts (`nosa_egress.py`), the Docker sandbox (`nosa_sandbox.py`: the
   change and the current code run side by side with no network; anything new reaching out, starting programs or
   writing outside its folders fails it), and the license gate (`nosa_license.py`: copied lines need a source that
   allows copying, and its license is recorded in `licenses/`).
5. **Put in** (`nosa_autorun.py`, `nosa_auto.py`): stays a proposal when it is over 400 changed lines, when 5
   changes already went in today, or when auto mode is paused. Otherwise: data backup, fast-forward merge with git
   hooks off, Nova restarts, your phone gets a line. Changes to the HUD's server or pages mark a Shannon check
   as due; you run it from Shannon.

## The watch

Every hour for 24 h after a change (`nosa_auto.py watch`, `nosa_health.py`). A change is rolled back (`git revert`)
and Nova restarted when, compared with the day before it, Nova:

- reached a host off the allow list (this also pauses auto mode),
- shows a new failure in a file the change touched,
- logs problems at more than twice the earlier rate (3 or more), or
- has the doctor restart things more than twice as often (4 or more).

A revert that conflicts stops: the change is marked stuck, auto mode pauses, and you get a phone alert. Rollback
restores code only; your data is backed up before each change but never restored on its own.

## Your controls

- Pause: `python nosa_auto.py stop <Vault>` (or put a `STOP` file in `<Vault>\auto`). Resume: `... resume <Vault>`.
- Status: `python nosa_auto.py status <Vault>`.
- Everything that went in, was rolled back or failed: `<Vault>\auto\changelog.md`, `ledger.json`, `alerts.md`,
  `proposals\`. The Memo Library's Changes tab shows the same.
- The allow list: `<Vault>\auto\allowed_hosts.txt`. Only you add hosts to it.
- Optional, admin: `scripts\nosa_egress_firewall.ps1` blocks a dedicated Python from the internet except through
  the allow list, so code can't go around the proxy.

## Setting it up

```
git clone https://github.com/lekietphamanh-maker/NOVApersonalAI C:\NovaLive
powershell -ExecutionPolicy Bypass -File scripts\nosa_auto_schedule.ps1 -Vault D:\NOVAvault -Live C:\NovaLive
```

Needs Docker Desktop (Linux containers), Node, Claude Code signed in, and the venv from Part C. It registers
"NOSA auto" (03:30, replaces "NOSA self-coding"), "NOSA auto watch" (hourly: watch, then IWT requests) and
"NOSA live Nova" (at sign-in). Close the Nova you started by hand first: the live one takes its place.

## Locked zone

Auto mode can't touch what proposal mode can't (S8b_SELFCODING.md, "Off-limits"), and the gates above run from
the NOSA checkout, so a change can't edit its own judges.

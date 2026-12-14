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

## What the writer can read

Claude Code writes each change with file tools only (Read, Glob, Grep, Write, Edit: no commands, no web, no MCP) and
nothing is asked: what isn't allowed is refused. Reads and writes are allowed only inside its throwaway work folder,
and these are denied outright, since a deny beats every allow: the Vault (it holds backups of all of Nova's data),
Nova's data folder, the second brain folder (also the folder the two PCs share) and the live Nova. A newer Claude Code
also gets `--restricted`. An older one without these flags doesn't write at all ("run claude update").

What self-coding itself reads to find work: your requests, the Reviewer's safe fixes, errors in `nova.log` from the
newest backup (they wait for your yes), failure notes (when, why and 80 redacted characters of the request), the IWT
queue and the other PC's `.nova\iwt` files, and OSV advisories. Never your notes, memory, mail, calendar or screen.

## The watch

Every hour for 24 h after a change (`nosa_auto.py watch`, `nosa_health.py`). A change is rolled back (`git revert`)
and Nova restarted when, compared with the day before it, Nova:

- reached a host off the allow list (this also pauses auto mode),
- shows a new failure in a file the change touched,
- logs problems at more than twice the earlier rate (3 or more), or
- has the doctor restart things more than twice as often (4 or more).

A revert that conflicts stops: the change is marked stuck, auto mode pauses, and you get a phone alert. Rollback
restores code only; your data is backed up before each change but never restored on its own.

## IWT (I Want This), in Faba

Paste a repo, a link (an article, a post) or an idea. Nova reads it the way self update would and runs the checks
that can run before any code exists (`iwt.py`): the never list, the license, hosts off the allow list, new packages,
the locked zone, fit with what Nova does, and the repo's age, size and stars. You get pros, cons, a verdict (add it,
add as an idea, your call, skip, refused) and the plan. **Enter self update** queues it in `<vault>\auto\iwt_queue.json`;
the hourly "NOSA auto watch" task builds it through every gate above. A refused one can't be queued.

**From the main PC.** Auto mode runs on the laptop, so IWT on the main PC sends through the folder the two PCs already
sync (Settings → Share with my other PC, on both): it writes `<shared folder>\.nova\iwt\<main PC>.json`, and the
laptop's auto mode reads every PC's file there (it finds the folder from its own Nova settings). After each run and
watch the laptop writes its timeline to `<shared folder>\.nova\changes\<laptop>.json`, so the main PC's Changes tab
shows the laptop's changes, tagged with its name, next to its own failed requests. Each PC writes only its own files,
so Syncthing never sees two PCs change one file.

## Your controls

- Pause: `python nosa_auto.py stop <Vault>` (or put a `STOP` file in `<Vault>\auto`). Resume: `... resume <Vault>`.
- Status: `python nosa_auto.py status <Vault>`.
- Everything that went in, was rolled back or failed: Memo → Library → **Changes** (`nova_changes.py`), one timeline
  of the ledger, both changelogs, phone alerts, Shannon checks due, IWT checks and failed requests. The files behind
  it: `<Vault>\auto\changelog.md`, `ledger.json`, `alerts.md`, `proposals\`.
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

# Approval-first self-coding: design and test build (2026-12-14)

Answer to the KEI2ND review of `e5b5358` (HeyClicky, 2026-12-13). Nothing here runs yet. Until Keith approves this
design, Part C stays where KEI2ND left it: no scheduler, auto runner, re-lock, IWT or Reviewer.

## What the review found, checked against the code

| Finding | Verdict |
|---|---|
| "NOSA nightly" defaults to 02:30, the same time as the existing "NovaVault Local Integrity" task | Correct. That task isn't one of Nova's scripts, so nothing in Nova knows about it. |
| Auto mode fast-forwards the live checkout with no per-change approval | Correct. That was the owner's choice on 2026-12-13; this design makes approval the default instead. |
| The writer can read and write outside its work folder | Correct. Since `dfea57d`, Claude Code's own rules deny the Vault, data folder, second brain and live Nova, but those are app rules inside Keith's account, not OS isolation. The probe result stands. |
| Docker and WSL are missing | Correct. The auto-mode sandbox gate needs Docker, and its setup script stops without it. This design doesn't need Docker. |
| Hourly jobs can overlap the nightly ones | Correct. There is no lock today. |

## The design

### 1. A separate Windows account does the writing

- A standard (not admin) local account `nosa-writer`, with its own profile. It has no git credentials and no GitHub token. Claude Code is signed in separately under it, which is the only credential it holds.
- NTFS permissions:
  - `nosa-writer` gets Modify on `D:\NOSA-work` only.
  - It gets an explicit Deny on `D:\NOVAvault`, `C:\NovaLive`, `C:\Users\keith` and the second-brain folder.
- The writer and every judge that runs code (tests, golden conversations, scorecard) run as `nosa-writer`, from a scheduled task registered with that account.
- Keith's account never runs code the writer produced before approval. It only reads the writer's diff and report.

### 2. One change, from task to live

1. **Export (Keith's account).**
   - It runs `git archive <commit>` into `D:\NOSA-work\inbox\<task>\`. That is a plain copy of the code with no `.git` and no hooks.
   - It writes `task.json` beside it: the task text, the base commit and git's id of the base tree. The Vault keeps its own copy, and only that copy is trusted later: the writer can change the inbox.
2. **Write and judge (`nosa-writer`).** Claude Code edits the copy and the judges run there. The writer's account produces `outbox\<task>\change.diff` and `report.json` with:
   - the base commit
   - `diff_sha256`
   - the judge results
3. **Recheck (Keith's account).**
   - It checks `diff_sha256` against the diff file and the base against `task.json`.
   - It runs the locked-zone and license checks on the diff text itself.
   - It shows the diff, the hashes and the judge results in Memo → Library → Changes, and in `proposals\<task>.md`.
4. **Approve (Keith only).** Keith types `python nosa_handoff.py approve <vault> <task> <diff_sha256>`. It works only for a diff whose recheck passed. The approval is stored in the Vault, which `nosa-writer` can't reach. A changed or stale diff no longer matches, so it can't be applied.
5. **Apply (Keith's account, a separate command).** It applies only if all of these hold:
   - the live checkout is clean
   - its HEAD equals the approved base
   - `git apply --check` passes
   - the hash still matches

   It then commits, restarts Nova, and the existing 24-hour watch and rollback take over. Nothing is ever pushed.

### 3. Scope: nothing from outside until Keith turns it on

A policy file, `D:\NOVAvault\auto\policy.json`, is written by Keith and unreachable for the writer. The defaults are:

```json
{"approval": "required", "third_party": false, "reviewer": false}
```

- **With `third_party` false:**
  - Off: the IWT queue (local and the other PC's files), OSV advisories and fetched source repos.
  - Allowed: Keith's own requests, failure notes and, once enabled, the Reviewer's safe fixes.
- **The locked zone is unchanged:** NOSA, the judges, the tests, the guards and approval queue, secrets, trading and Shannon limits, `ui/core.js` and the Workplace files.
- **`"approval": "automatic"`** brings back the 2026-12-13 behaviour. Only Keith can set it, by editing the file.

### 4. Reviewer

It stays off until reviewed. When it is turned on, it runs as `nosa-writer` on an exported copy, reads only, and writes its findings to `outbox\reviews\`.

### 5. No overlap

- **One lock** for every NOSA job: the operating system's lock on `D:\NOVAvault\nosa.lock` (a byte-range lock on Windows, `flock` elsewhere). `nosa.lock.json` beside it names the holder, for messages only.
  - A job that finds the lock held logs "Skipped: …" and exits.
  - The OS drops the lock when the holding process ends, however it ends. So a crash leaves no stale lock, and nothing clears a lock by age or PID.
- **The integrity task stays untouched.** Every NOSA job reads its state and next run time (`Get-ScheduledTask` + `Get-ScheduledTaskInfo`, 30 s timeout). It starts only if the task is `Ready` with a next run further away than the job's time limit (auto run 4 h, IWT 2 h, watch 1 h, proposal run 4 h, nightly 3 h, Reviewer 1 h). Anything else stops it before it starts:
  - `Running`, `Queued`, `Disabled`, `Unknown`, or a state the code doesn't know;
  - `Ready` with no next run, or one it can't read;
  - a failed or timed-out query, or Windows not showing the task. A Windows PC without that task says `"integrity_task": "absent"` in `policy.json`.
- **While a job runs,** a watchdog stops it:

  | Cause | Stopped within |
  |---|---|
  | The job passes its time limit | about 1 s, even while a task query is still out |
  | The integrity task starts, or its state stops being one that passes | 105 s: one 60 s wait between looks plus 45 s for the look (30 s query timeout and time to end PowerShell) |
  | A look gets no answer in 45 s | that 105 s as well; the slow look itself is the reason |
  | The watchdog itself fails | at once |

- **How a stop works:**
  - It writes the reason to stderr and `nosa-stopped.log`, then ends NOSA's process with exit code 3.
  - If the log can't be written, or there is no stderr, the process still ends. If the stop itself fails, the watchdog ends the process anyway.
  - On Windows, before a job starts, NOSA's process puts itself in a Job Object that ends everything inside when the process ends, then starts a test Python and asks Windows whether that Python landed inside. If Windows refuses the Job Object, or the test Python is outside it, the job doesn't start. A stop also ends everything in the Job Object before NOSA exits.
  - This is meant to end every program the job started, with the process: on a stop, a crash, a kill, or a normal finish that leaves one running. **Found on KEI2ND (2026-12-17, test copy at 7077d0c):** the only Python there is the Microsoft Store one (`WindowsApps\PythonSoftwareFoundation.Python.3.13`), and Windows starts every `python.exe` it launches through app activation, outside NOSA's Job Object. That is why a started program outlived the v4 stop and kill. NOSA now refuses to start a job there and says so, and the Job Object tests pass through that refusal. GitHub's Windows runner (python.org Python, plain and through a venv launcher) passes all of them with the programs inside. So NOSA on KEI2ND needs Python from python.org, in a venv the NOSA scripts get with `-Python`.
  - On macOS and Linux only NOSA's own process ends.
- **Times:**
  - The 02:30 integrity task stays as it is.
  - "NOSA nightly" moves to 04:00.
  - The proposal run moves to 05:00.
  - The hourly watch needs no window of its own: the time-limit check skips any run that could reach 02:30.
- **Missed runs:** a missed run runs once, at the next wake. Runs never queue up. The scheduled tasks use `MultipleInstances IgnoreNew` on top of the lock.

### 6. Proof before anything is enabled

`scripts\nosa_isolation_probe.ps1` runs as `nosa-writer`, started with Windows' `runas` (which asks for the password; the script never sees it). It must print `PASS` for each line:

- Reading a canary in the locked fixture (stands in for `D:\NOVAvault` and `C:\NovaLive`) and in your profile → access denied.
- Writing in each of those folders → access denied.
- Writing in the workspace → allowed.
- No `GH_TOKEN`, `GITHUB_TOKEN`, `GH_ENTERPRISE_TOKEN` or `GITHUB_PAT` variable, by name only.
- No `.git-credentials`, git `credentials`, GitHub CLI `hosts.yml` or `.ssh` in the account's profile, by path only.

The probe never starts git or any other program, never calls a credential helper or Credential Manager, and never opens a file that could hold a token. So Credential Manager is not checked; a new account starts with it empty.

With `-NetworkCheck` it also opens a TCP connection to `api.anthropic.com`, `github.com` and `example.com` on 443, sending no data. That result is reported, not assumed. These scripts add no firewall rule, so network limits stay unproven until a rule exists and this check shows it blocking.

Still to prove later, once steps 3 and 4 exist: the Claude Code limits from `dfea57d` inside the account, and the writer runner actually running as `nosa-writer`.

## Build order, after Keith approves this design

Each step ends with tests, a push and a report, and enables nothing on the laptop by itself.

1. `policy.json` with the defaults above. Auto mode then refuses to apply anything without a matching approval.
2. The lock and the integrity-task check in every NOSA entry point, plus the new default times in the schedule scripts.
3. Export, inbox and outbox, and a writer runner that works from the inbox and outbox only.
4. `approve` and `apply`, bound to the base commit and `diff_sha256`.
5. `scripts\nosa_writer_account.ps1`, run by Keith as admin. It creates the account and sets the permissions, and checks each step.
6. `scripts\nosa_isolation_probe.ps1`.

Only after the probe passes on KEI2ND does anything get scheduled, and even then nothing goes live until Keith types an approval.

## Test build (Keith approved 2026-12-14: isolated test copy on KEI2ND only)

Built, not pushed or merged:
- Step 1: `nosa_policy.py`, with these defaults (`approval` required, `third_party` off, `reviewer` off).
  - A passing change stays a proposal, named by `diff sha256 <hash> on base <commit>`.
  - IWT and advisories aren't gathered.
  - The nightly check and `nosa_reviewer.py` skip the Reviewer.
  - `nosa_auto.py status` prints the policy.
- Step 2: `nosa_lock.py` wraps auto run, watch and IWT, the proposal run, the nightly check and the Reviewer, as in section 5.
  - The watchdog bounds in section 5 are tested in real time with smaller numbers. The Job Object tests run only on Windows: they stop a job, then kill one, and check that a program the job started ends both times, once with the plain interpreter and once through a venv launcher (where NOSA refusing to start also passes); and they check the refusal when a started program would be outside the Job Object.
  - The schedule scripts' defaults moved to 04:00 (nightly) and 05:00 (proposal run). No task was created or changed.
- Steps 5 and 6: `scripts\nosa_writer_account.ps1` (fixtures only) and `scripts\nosa_isolation_probe.ps1`.
  - The setup script stops before any change if the account, the test folder or the profile fixture already exists. It creates every file and folder new, checks each `icacls` call, and reads the permissions back before it writes the canaries.
  - The probe gives its test files new unique names and writes each run's result to a new file.

- Steps 3 and 4: `nosa_handoff.py` (`export`, `write`, `recheck`, `approve`, `apply`).
  - `export`, `recheck` and `apply` run inside the NOSA lock. `write` runs as `nosa-writer`, which can't reach the Vault or its lock; it works only in `<work>`.
  - The writer's account runs the off-limits and tests judges. The brain and UI judges aren't in this path yet.
  - Your account's recheck trusts nothing from the outbox. It checks the diff's SHA-256 and base against the Vault's record, applies the diff to a fresh copy of the base, and runs the off-limits and test-lock checks itself. A forged "passed" report, an off-limits file, a changed base or a changed test lock is rejected.
  - `apply` refuses a diff whose SHA-256 differs from the approved one, a live checkout that is dirty or has moved off the approved base, and a task that was applied already. It backs up Nova's data, commits the change, and puts it in the auto-mode ledger, so the 24-hour watch and rollback take over.
  - These commands are run by hand. No scheduled task runs them yet.

## Writer access on KEI2ND (2026-12-17)

**Found:** the probe passed (16 PASS, 0 FAIL), and its `default-fixture` lines showed the gap it was built to show. A new folder at a drive's root lets every signed-in account read and change it (`Authenticated Users: Modify`), and `nosa-writer` is one of them. `D:\NOVAvault` and `C:\NovaLive` are such folders, so the writer could reach both.

**Fix:** `scripts\nosa_writer_access.ps1`, run by Keith as admin after `nosa_writer_account.ps1`.
- It makes `D:\NOSA-work` with Modify for `nosa-writer`.
- It gives `nosa-writer` a Deny on everything, inherited by what's inside, on `D:\NOVAvault`, `C:\NovaLive` and Keith's profile. Other folders, such as the second brain, are added with `-Protect`.
- It reads every rule back. It refuses before any change when the account or a folder is missing, a folder is a whole drive, or the workspace overlaps a protected folder. Running it again is safe.
- It then reports what a Deny can't cover:
  - folders inside that don't inherit permissions (Windows lets any account pass through a folder it can't open, to reach one inside that lets it in);
  - other top-level folders on the same drives that the writer can still write in.
- It refreshes the probe in `D:\NOSA-test\workspace\probe` and prints the probe command with `-Protected`. The probe lists each real folder as `nosa-writer` and expects `DENIED`. It never writes in them.

The Windows tests run the script on throwaway folders with the built-in Guest account standing in for `nosa-writer`. They need an admin process, so a normal window skips them.

**Still to do before the writer runs at all:**
- The writer needs its own Python and Claude Code. Your Python and your Claude Code live in your profile, which it is now denied.
- One change by hand, end to end: export, `write` with `runas`, recheck, approve, apply.
- Then the scheduled run.

# Approval-first self-coding: proposed design (2026-12-14, not built)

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
   - It writes `task.json` beside it: the task text, the base commit and the base tree's SHA-256.
2. **Write and judge (`nosa-writer`).** Claude Code edits the copy and the judges run there. The writer's account produces `outbox\<task>\change.diff` and `report.json` with:
   - the base commit
   - `diff_sha256`
   - the judge results
3. **Recheck (Keith's account).**
   - It checks `diff_sha256` against the diff file and the base against `task.json`.
   - It runs the locked-zone and license checks on the diff text itself.
   - It shows the diff, the hashes and the judge results in Memo → Library → Changes, and in `proposals\<task>.md`.
4. **Approve (Keith only).** Keith types `python nosa_auto.py approve <task> <diff_sha256>`. The approval is stored in the Vault, which `nosa-writer` can't reach. A changed or stale diff no longer matches, so it can't be applied.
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

- **One lock file** for every NOSA job: `D:\NOVAvault\nosa.lock`, created with exclusive create. It holds the PID and start time.
  - A job that finds the lock held logs "skipped: busy" and exits.
  - A lock older than 6 hours with a dead PID is cleared.
- **The integrity task stays untouched.** Before starting, every NOSA job also checks `(Get-ScheduledTask 'NovaVault Local Integrity').State`. If that task is `Running`, the job skips.
- **Times:**
  - The 02:30 integrity task stays as it is.
  - "NOSA nightly" moves to 04:00.
  - The proposal run moves to 05:00.
  - The hourly watch skips the 02:00–05:59 window.
- **Missed runs:** a missed run runs once, at the next wake. Runs never queue up. The scheduled tasks use `MultipleInstances IgnoreNew` on top of the lock.

### 6. Proof before anything is enabled

`scripts\nosa_isolation_probe.ps1` runs as `nosa-writer` and must print `PASS` for each line:

- Reading a canary in `D:\NOVAvault`, `C:\NovaLive` and `C:\Users\keith` → access denied.
- Writing a canary in each of those folders → access denied.
- Writing in `D:\NOSA-work` → allowed.
- `git credential fill` for github.com → no credential.
- `cmdkey /list` → no saved credentials for github.
- The Claude Code limits from `dfea57d` still apply inside the account.

It also tries outbound HTTPS to a host other than Anthropic and the package registries. That result is reported, not assumed. Per-user firewall rules need a separate check on Windows, so network limits count as unproven until this line passes.

## Build order, after Keith approves this design

Each step ends with tests, a push and a report, and enables nothing on the laptop by itself.

1. `policy.json` with the defaults above. Auto mode then refuses to apply anything without a matching approval.
2. The lock and the integrity-task check in every NOSA entry point, plus the new default times in the schedule scripts.
3. Export, inbox and outbox, and a writer runner that works from the inbox and outbox only.
4. `approve` and `apply`, bound to the base commit and `diff_sha256`.
5. `scripts\nosa_writer_account.ps1`, run by Keith as admin. It creates the account and sets the permissions, and shows each command first.
6. `scripts\nosa_isolation_probe.ps1`.

Only after the probe passes on KEI2ND does anything get scheduled, and even then nothing goes live until Keith types an approval.

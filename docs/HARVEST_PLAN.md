# Harvest plan: code from the repos you sent, into Nova

Status: **plan only. Nothing is built until you say go.** Saved 2026-12-08.

Scope: all 89 GitHub links you have sent me.
- 84 cloned and triaged: license, file tree, and the actual files read.
- 5 could not be reached: `htongyai/holo-e` (private or deleted); `chatwoot/cha`, `beenuar/A` and `Comfy-Org/Co` (the links are cut short); `collidingScopes/fun-with-cv-tutorials` (private).

## Part 1: stabilize and improve (S0–S16, first)

**Order, decided 2026-12-09:** Part 1 makes Nova stable and adds self-coding (S8b). Part 2 (F1–F14) adds the features, and starts only after S16. Reviewed against main at `581113a` (local copy is level with main).

**Every step works the same way:**
1. It starts only on your "go" plus the step number.
2. A step that touches UI runs `record` before the change and `record --check` after, so no control disappears or moves.
3. It ends with both test suites passing, a local commit and a report to you. Push and publish happen only when you say so.
4. Files that Claude Code is working on in Workplace stay untouched until that work is done: `workplace.py`, `workplace_actions.py`, `ui/workplace.js`, `ui/workplace.css`, `tests/test_workplace.py`. Findings in those files are listed, not fixed.
5. `ui/core.js` (the Nova orb) is never changed.

| Step | What | Code taken from | Done when | Size |
|---|---|---|---|---|
| **S0** | **Baseline, read-only.** Re-check the audit against main. Run the Unslop detector on Nova's UI (`ui/`, `creative/`, `phone/`, vendor folders excluded) and `record` every link, field and handler. Write the review: score /24 where it can be judged, heavy/light/healthy per surface, findings grouped Critical/noticeable/minor with file:line, false positives marked, split into (a) broken/hidden/moved controls (b) lying numbers/labels (c) nested cards/default styling (d) accessibility (e) copy slop. No edits. | Unslop (MIT) | You have the report | S |
| **S1** | **Unslop chart, a doc only.** Draft `.unslop-anything/chart.md`: Nova's top tasks; the brand to protect (gold orb, rooms and Roommasters, galaxy, Hand Music, Iris, creative, Workplace, Trading, Shannon, REA, Anatomy, Network, Miss Minutes/JARVIS); never-move controls; `core.js` untouched; style direction options with trade-offs; a 5-line direction for each heavy surface, smallest first. | Unslop | You approve the chart | S |
| **S2** | **Small fixes.** Harden the flaky `test_creative_browser`. Fix the OmniRoute text (`ui/app.js:970`). Add the humanizer check on replies. Install the Unslop skill as a project skill pinned at 3.5.0 (`449e69e`), with its MIT notice. The Workplace blueprint pictures (`ui/workplace.css:89-90`) wait for the Workplace work to finish. | humanizer, Unslop | Tests green | S |
| **S3** | **Gesture feel** (Wave 9): one pinch detector, release/loss holds, fist ≠ pinch, cooldowns, voice verbs, 5-frame confirm, drag at depth, axis lock, one constants block. | Alan (read-only, own code) | Gesture tests + `record --check` | M |
| **S4** | **Security.** Wave 1 + Phase 1 as planned, plus OpenJarvis copied in: `ssrf.py` → every outgoing fetch; `credential_stripper.py` → logs and anything sent to cloud brains; `taint.py` → email, web and file text is labelled "external" and can't trigger a write tool without approval; `capabilities.py` → each tool and Roommaster gets an explicit allow list; `loop_guard.py` replaces `RepeatedStep` (catches A-B-A-B loops and polling budgets). Their regex injection scanner is compared with qorgau's guard and the stronger one is kept. One approval queue. | OpenJarvis (Apache), qorgau, QuantIAN | Security tests per guard; nothing duplicated | L |
| **S5** | **Reliability.** Logging, tool errors, atomic saves, HUD guards. A doctor check shaped like `jarvis doctor`: brains, models, mic, camera, helper, disk, ports and versions, with one line each. Per-call telemetry (latency, tokens, cost, watts) merged into the existing request log. **PostHog** ported from OpenJarvis: off by default, consent in Settings, sends to your own PostHog project, with their event allow-list and redaction. | OpenJarvis | Doctor shows all green on your PC; analytics off unless you turn it on | M |
| **S6** | **Memory.** Beliefs with evidence and decay, trusted-memory wording, llmfit data. OpenJarvis `hybrid_search` (keyword + meaning) under `notes_search`. Their `FactExtractor` only **suggests** facts into a review list; Nova still saves only what you approve ("remember only when asked" stays). **obsidian-skills** (MIT) installed next to claude-obsidian through Downloads, so Claude Code (and Hermes, if S8 picks it) writes Obsidian Markdown, properties, Bases and Canvas correctly the first time: no broken wikilinks or properties in the vault. | OpenJarvis, obsidian-skills | Recall tests; nothing saved without you | M–L |
| **S7** | **NOSA.** Vault (backup, locked tests, golden conversations, restore drill) + Reviewer every 3 days on your subscription; Graphify code map; fake-desktop tests; nightly drift test; run budgets (from old stage 14). The Reviewer also runs the Unslop detector: it auto-fixes only safe classes and flags taste calls to you. Spare laptop + SSD + Tailscale pairing. | Graphify, atticus, Unslop | A full restore works from the Vault | L |
| **S8** | **Brain scorecard.** `evaluate.py` grows into OpenJarvis's scorecard: accuracy + latency + energy (their `energy_amd.py`, checked on the RX 6600 XT) + cost, beside the safety checks that stay the gate (owner, Dec 11: the 3 behaviour checks, approval denial required; facts and recall count toward accuracy). Settles Hermes vs Qwen. Auto-tune uses it. | OpenJarvis bench/evals | One verdict per brain, on your PC | M |
| **S8b** | **Self-coding** (your main new function, 2026-12-09). **Who writes:** Claude Code on your subscription, through Nova's existing Claude Code route; the local brain is too weak for code. **What it works from:** doctor/log errors, NOSA Reviewer findings, Unslop findings, what Nova learned, and your requests. **Where:** every change is made on its own git branch in a throwaway sandbox on the spare laptop (Cua-style Linux desktop + a git worktree), never in the running Nova. **Judges** (Nova can't edit any of them): the locked tests, golden conversations, the S8 scorecard (no brain gets worse), the Unslop detector + `record --check`, and the S4 guards. **Off-limits to self-coding:** NOSA itself, `tests/`, the security guards and approval queue, the deny/confirm lists, CI files, secrets, `ui/core.js`, Workplace files while Claude Code works there, and trading/Shannon limits. **Outside text:** a change that came from web/GitHub/email text is tainted and always waits for your yes. **Promotion:** passes all judges → runs 1 day as a canary on your PC with NOSA watching errors, doctor and golden conversations → kept, or auto-restored to last good. A morning changelog says what changed, why, with an Undo button. GitHub pushes still only on your "push". Run budgets cap time and cost per day. **Two phases:** while steps S9–S16 are being built it runs in **proposal mode** (makes and tests changes, shows them, doesn't promote), so there is only one writer at a time; after S16 it switches to **auto mode**. | old stage 12 + Cua (MIT) | A planted bug gets fixed, tested, canaried and promoted on its own; a bad change gets auto-restored | L |
| **S9** | **Voice.** Silero VAD, fast paste for dictation. OpenJarvis's faster-whisper is benched against the current whisper, and the faster one stays. | Handy, OpenWhispr, OpenJarvis | Voice tests + latency numbers | M |
| **S10** | **Desktop hands, reliable.** The autopilot (task 81) acts through UI Automation patterns (Invoke / SetValue / Toggle) so it doesn't take your mouse; the glide stays for "show me". Deny list and confirm list enforced on every action. | Cua pattern (MIT) | Fake-desktop tests | M–L |
| **S11** | **One scheduler.** Briefing, reminders, daily watch and the news run on one scheduler, OpenJarvis style: cron, saved to disk, missed runs caught up after sleep, cost per run. Their `morning_digest` structure is used to tidy `daily_brief.py`. | OpenJarvis scheduler | No missed or double runs across a reboot | M |
| **S12** | **Collectors that don't break.** One shared page reader for news and watch; Scrapling's adaptive parser so collectors survive site redesigns. **Defuddle** (MIT) is the reader's main-content step: a page becomes clean Markdown without menus and ads, so clippings read well and the brain spends fewer tokens (run through Node when it's on the PC, today's Python reader as the fallback). No new sources. | Scrapling (BSD), Defuddle (MIT) | Collector tests on saved pages | M |
| **S13** | **Unslop treatments**, one surface at a time in the order the chart approved, smallest first: shared components first, `record` / `record --check`, before/after screenshots, tests. Healthy surfaces untouched. Workplace goes last, after its work is done. | Unslop | Each surface's follow-up visit shows its findings fixed | L |
| **S14** | **Safety leftovers.** Paper-trade risk check in Trading; RoE gate for Shannon Deep (#184); sigil accuracy test for Iris. | day-trader, Decepticon idea | Tests | S–M |
| **S15** | **Cleanup.** Split `dashboard.py` (5,027 lines) and `agent.py` (1,364) behind tests, no behaviour change; one copy of three.js instead of two (`creative/vendor` + `ui/circuit/vendor`); remove the leftover AiSOC ledger path in `shannon_runner.py:160` (AiSOC was taken out earlier for faking results); dead code. Unslop follow-up on every surface. | — | Both suites green; no behaviour change | M |
| **S16** | **Release.** Before I ask you to publish: a full recheck of everything changed since the last release (code review, cleanup of dead code and duplicates, speed optimisation on slow paths), both test suites green on Windows and macOS CI, then version, release notes and the CI proposal applied by you (below). Only then do I ask for "publish". The same recheck runs before every Part 2 release. | — | Release published | S |

Order: S0–S2 can start today. S7 needs the spare laptop and SSD. S8b needs S4, S7 and S8 done; it runs in proposal mode until S16, then auto mode. S13 needs the chart approved in S1. S15 runs last so the splits cover everything above.

**CI proposal** (you apply it on GitHub, because workflow files need your token):
- `build.yml` already runs the full pytest on Windows and macOS and every Node test. The brief's "only 4 Node files" is out of date.
- Add one job: `uses: erkamyaman/unslop-anything@<449e69e full SHA>`, with `path: ui creative phone`, `fail-on: critical`, `platform: web`, and SARIF upload. Raise to `noticeable` after S13.
- Waivers live in the chart or config, never as silent ignores.

**What Unslop can't judge** (still yours to review by eye):
- Most of Nova's look is drawn on canvas and three.js: the orb, galaxy, rooms, avatars and holograms. The detector reads code, not pixels, so those surfaces are only partly covered.
- Gesture feel, voice, personality, and lag or battery.
- Bugs. Its biggest complaint, "it's broken", is the tests' job.

## Part 2: features (moved in from Parked on 2026-12-09; they start only after S16)

The same rules apply: each step starts only on your "go", ends with tests green, a local commit and a report to you, and pushes only on your "push". **One writer at a time:** while a step is being built, self-coding stays in proposal mode, and it returns to auto mode between steps. Every feature gets the S4 guards, a NOSA backup before it starts, and Unslop `record` for any UI change.

| Step | What | Needs | Size |
|---|---|---|---|
| **F1** | ~~**OpenJarvis trial**~~ **Skipped by the owner (2026-12-10).** Its safety checks move to the start of F2 (install + doctor, analytics and miner verified off, owner-only phone channel). Original plan: trial on the spare laptop (the old 6b checklist): install + doctor, analytics and miner verified off, morning digest vs Nova's briefing for 5 days, memory check, bench with the AMD power rail, Windows install check, owner-only phone channel. Nothing in Nova changes. | S7 (spare laptop) | M (a week) |
| **F2** | **Base done 2026-12-12** (`openjarvis_service.py`): safety checks at 1.0.4 run, wheel pinned by hash, analytics forced off, NVIDIA probe and update check off, web page deleted, this PC or Tailscale only with an API key; slices (a)–(f) next. **OpenJarvis as a service under Nova** (starts with F1's safety checks, since the trial was skipped), pinned to one version by NOSA, Python 3.13, localhost or Tailscale only. In slices: (a) its 8 agents through the approval queue, with CodeAct only in the Docker sandbox; (b) its skills format and importer, each skill license-checked (MIT/Apache/BSD) and scanned; (c) learning from usage history, which feeds proposals into self-coding and routing and never changes Nova directly; (d) ~30 channels as **owner-only DMs**, with public-posting ones (X, Reddit, Mastodon, Twitch) read-only; (e) ~35 app connections, read-only unless a write goes through approval; (f) the MacBook as an extra brain (MLX). | F1 | L |
| **F3** | **Document brain** (RAG-Anything sidecar, Python 3.13): school PDFs, slides and exams with doc/page/figure citations; first an experiment with 5 PDFs and 20 questions; indexing at night. | S6 | L |
| **F4** | **Muse-style browser**: its own Edge profile, numbered page controls, look → act → verify, live panel (Take over / Pause / Stop), task queue, the deny/confirm lists. It stops at CAPTCHAs. | S4, S10 | L |
| **F5** | **Workplace and build**: teardown views, Tron pull-apart view, Project path, control of OBS / Blender / FreeCAD / LibreOffice. Starts after Claude Code's Workplace work is done. | Workplace work finished | L |
| **F6** | **Map and offline**: God's Eye layers (**not** the ALPR-camera or CCTV layers), the sun-position check, the Kiwix catalog. | — | M |
| **F7** | **New news sources** from last30days (Reddit, Hacker News, Bluesky, YouTube, TikTok, Instagram, arXiv, Techmeme), through the S12 page reader. | S12 | M |
| **F8** | **AiSOC on real alerts only**: Shannon Deep scan findings, Defender and Windows event-log alerts, new devices from the Network panel. Grouping, MITRE mapping and a replayable log, recovered from `ad99d0f`. No scripted or simulated findings, ever. | S4, S14 | M |
| **F9** | **Batch A**: Kronos forecast in Trading (paper only), true depth (Depth Anything), eye-gaze input, fingertip air-buttons, clap and mouth-scroll, Bellingcat link from Geo (verification only), Hand Music second hand, God's Eye globe turned by hand. | S3 | L |
| **F10** | **Batch B**: raea scene loop, fluid hologram materials, Kalman object tracking, fitness exercises with rep counting, screenshot-to-code, GPX run replay, Portfolio Theme Library (#130), proactive inbox and meeting prep (#103, mail is drafted, never sent). | — | XL |
| **F11** | **Separate apps**, each downloaded only when you say yes and run beside Nova: OmniVoice, Duix-Avatar, Wan2.1, Strata (as a Custom brain), MiroFish, Ultralytics. The AGPL ones run as separate programs; their code never goes into Nova. | — | M |
| **F12** | **Pearl miner, Mac version only**: off by default, Apple Silicon processor, address only (keys stay in Pearl's wallet), status, power and temperature, a Stop button, and starting it needs your confirmation. Not in the Windows build. | Mac port (task 102) | S–M |
| **F13** | **Hardware**, each started when the parts are on your desk: RuView WiFi sensing, radar and LiDAR, ESP32 whole-house, iOS companion app, phoneuse. | parts | L |
| **F14** | **Unslop for Hermes**: only if the S8 scorecard moves Nova's brain to Hermes. One chart, no second copy. | S8 verdict | S |
| **F15** | **Max Footprint safety checks** (your own accounts only): (a) breach check for **your own** email through Have I Been Pwned (the email search needs a paid HIBP key, stored in the secrets store); (b) a password leak check through Pwned Passwords, where only the first 5 characters of the password's SHA-1 hash leave the PC (free, no key); (c) a scam check for calls and texts: local pattern rules (urgency, gift cards, "verify your account", spoofed bank/IRS), with how to block and report (forward texts to 7726, FTC). It never looks up who a number belongs to. | S4 | S–M |

| **F16** | **Obsidian stack** (the full list and a verdict per repo are in the appendix "Obsidian stack" below). (a) **Clippings:** Nova's clip notes use the same properties as the official Web Clipper and kepano's clipper templates (source, author, published, created, tags, and "verified" vs "caption only" for reels), so a link you share with Nova and a page you clip in the browser land as the same kind of note in `Clippings/`. (b) **Vault layout:** kepano's bottom-up layout (Categories, Clippings, Daily, Notes, References, Templates, Bases) offered as an option for a new vault; an existing vault is only reorganised after you see the moves and say yes. (c) **Canvas:** the Library and the galaxy export to JSON Canvas files Obsidian opens; Workplace export comes later, once Claude Code is done in those files. (d) **Places:** place notes (trips, Da Nang, Wilmington, clients' offices) get coordinates the way obsidian-geocoding-properties does it, and Nova's map shows them, as in obsidian-maps. Verification only: never a person's address or whereabouts. (e) **Yearly review:** a review note template of our own, in the spirit of kepano's 40 questions (that repo has no license, so the idea only). (f) **Headless sync:** a decision, not a build: a home-lab PC syncing the vault around the clock goes through the privacy check first. | S6, S12 | M |

## Parked

Nothing. Everything is in Part 1 (S0–S16) or Part 2 (F1–F16).

## Never (refused, not parked)

- God's Eye ALPR-camera and CCTV layers; tracking or alerting on a person; home addresses or live locations; minors; reverse phone lookup; leaked breach data.
- Scrapling's anti-bot / Cloudflare bypass; solving CAPTCHAs.
- Live trading, broker keys or real orders without your explicit approval.
- Uncensored or abliterated models in Nova's brain chain.
- OpenJarvis's savings leaderboard (it sends your name and email) and its default PostHog endpoint.
- Cua's AGPL perception model, and any GPL/AGPL code inside Nova.

## Superseded: earlier master build order (kept for reference, replaced by the plan above)

This is everything approved up to 2026-12-09, Wave 10 included. **The freeze point is the end of this list:** nothing gets added until stage 17 is done, and a new idea goes into a new list. Each stage still runs only after your "go", and ends with both test suites passing, a local commit, a report to you, and your "push".

| Stage | What | From | Size |
|---|---|---|---|
| 0 | Read-only re-check of the audit against main | Phase 0 | S |
| 1 | **Gesture feel**: one pinch detector with release/loss holds, wider hysteresis, fist ≠ pinch, cooldowns, voice verbs, 5-frame pose confirm, drag at depth, axis lock, one constants block | Wave 9 | M (1 session) |
| 2 | **Small fixes**: harden the flaky creative test, fix the OmniRoute text, blueprint pictures in Workplace + Immersive; **humanizer** rules (MIT) as a final check on Nova's written and spoken replies, on top of the existing anti-slop rules; install the dev-time skills below into `.claude/skills` | held fixes + reel | S |
| 3 | **Security**: injection guard, browser address guard, execute guard, tamper-proof approval log; verified downloads, local-server auth (creative routes), secrets store, router privacy, Secure Mode, F-D7/F-D8, screen allow-list, first-run autopilot, approval timeout, one approval queue with no self-approval; OpenJarvis guards copied in (SSRF, credential stripper, taint, capabilities, loop guard); its regex injection scanner compared with qorgau, the stronger kept | Wave 1 + Phase 1 + OpenJarvis | L (2–3 sessions) |
| 4 | **Reliability**: logging, tool errors, atomic saves, HUD guards, doctor check (OpenJarvis `doctor` ideas); **PostHog** analytics ported from OpenJarvis, pointed at your own project, off by default | Phase 2 + OpenJarvis | M |
| 5 | **Memory**: beliefs with evidence and decay, trusted-memory wording, llmfit speed data | Wave 2.1, 2.3, 2.5 | M–L |
| 6 | **NOSA**: Vault (backup, locked tests, golden conversations, restore) + Reviewer every 3 days on your subscription; fake-desktop tests, nightly drift test; spare laptop + SSD, Tailscale pairing ; **Graphify** (Apache) code map, built locally with tree-sitter (no LLM), so the Reviewer reviews in slices that know what calls what | Phase 3 + Wave 2.2, 2.4 | L |
| 6b | **OpenJarvis trial** (spare laptop, after the CHM final): install + doctor, analytics/miner verified off, morning digest vs Nova's briefing for 5 days, memory check, Hermes vs Qwen bench with AMD watts, Windows install check, owner-only phone channel. Nothing in Nova changes | OpenJarvis | M (a week, mostly unattended) |
| 6c | **OpenJarvis core under Nova** (only if 6b passes; one "go" per slice): 1 briefing + scheduler + agents, 2 skills + trace learning behind approval, 3 brain routing + evals + telemetry + MacBook node, 4 owner-only channels + connectors + MCP/A2A, 5 doctor/installer plumbing. Version pinned by NOSA | OpenJarvis | L |
| 7 | **Voice**: Silero VAD, fast paste for dictation | Wave 5 | M |
| 8 | **Daily learning + news**: GitHub/IG/TikTok/news intake into knowledge, news as retrieval (store all, cluster, summarise top stories nightly), one shared page reader ; **last30days** fetchers (MIT: Reddit, Hacker News, Bluesky, YouTube, TikTok, Instagram, arXiv, Techmeme, mostly no key) as the intake sources; **Scrapling** parser (BSD) with adaptive element tracking so collectors survive site redesigns. Its anti-bot / Cloudflare bypass is **not** taken. | Phase 4, 5 + Wave 3.2 | L |
| 8b | **Document brain** (RAG-Anything, MIT, as a sidecar service): your school PDFs, slides and exams, manuals and Nova docs indexed with figures, tables and equations; every answer cites doc, page and figure; `notes_search` stays the offline fallback | Cua + RAG brief | L |
| 9 | **Muse-style browser**: own Edge profile, numbered page controls, look → act → verify, live panel (Take over / Pause / Stop), Sentry approvals, task queue | Phase 7 + Wave 3.1 | L |
| 9b | **Desktop hands** (Cua patterns, MIT, borrowed natively): act through UI Automation (Invoke / SetValue / Toggle) so Nova fills forms and homework sheets without taking your mouse; the cursor glide stays for "show me"; a hard deny list and a confirm list for every action | Cua + RAG brief | M–L |
| 10 | **Workplace / build**: teardown in Workplace + Creative, Tron pull-apart view, sigil accuracy test, Project path, OBS / Blender / FreeCAD / LibreOffice control | Phase 6, 6b + Wave 6, Wave 4 | L |
| 11 | **Map, offline, trading, security tools**: God's Eye layers, Kiwix catalog, paper-trade risk check, Geo sun check, RoE gate | Wave 7, 8 | M |
| 12 | **Self-coding** (+ Cua sandbox: Nova's own changes, GitHub code and Shannon self-attacks run first in a throwaway Linux desktop on the spare laptop, then reach the real PC only after the tests pass): Nova writes code, NOSA's locked tests + golden conversations + 1-day canary judge it, morning changelog with undo; GitHub installs behind the license check | Phase 8 | L |
| 13 | **New-feature batch A** (small, high value): Kronos forecast in Trading, true depth (Depth Anything), gaze input, fingertip air-buttons, clap + mouth-scroll, Bellingcat link from Geo, Hand Music second hand, God's Eye hand-globe | Wave 10A | L |
| 14 | **New-feature batch B** (bigger builds): raea scene loop, fluid hologram materials, Kalman object tracking, fitness exercises + rep counting, screenshot-to-code, GPX run replay, Portfolio Theme Library, proactive inbox + meeting prep, NOSA run budgets | Wave 10B | XL |
| 15 | **Separate apps/models** (each downloaded only when you say yes, run beside Nova): OmniVoice, Duix-Avatar, Wan2.1, Strata as a Custom brain, MiroFish, Ultralytics; **Pearl miner, Mac version only** (OpenJarvis, off by default, Apple Silicon MacBook, address-only, never in the Windows installer) | Wave 10C + OpenJarvis | M |
| 16 | **Cleanup** across the repo | Phase 9 | M |
| 17 | **Hardware** (each starts when the parts are on your desk): RuView, radar/LiDAR, ESP32 + house, iOS companion app, phoneuse | Wave 10D | L |

Stages 1–2 can start today. Stage 6 needs the spare laptop and SSD set up; 6b starts after it and after your CHM final; 6c only if 6b passes. Stage 12 depends on stage 6 being live. Stage 17 items wait for their hardware. Cleanup (16) runs after the feature batches so it covers them too.

## The "10 repos" reel (2026-12-09)

| Repo | License | Verdict |
|---|---|---|
| ponytail | MIT | **Dev-time skill.** The smallest change that works, on every stage and in NOSA's Reviewer prompt. Already available in this session. |
| impeccable | Apache | **Dev-time skill.** `audit` / `critique` on each UI stage (2, 10, 13, 14). |
| hallmark | MIT | **Dev-time skill, for new pages only** (teardown, Project path). Nova's HUD and orb (`core.js`) are not restyled. |
| diagram-design | MIT | **Dev-time skill.** Diagrams for Nova's docs and plans. |
| taste | **no license** | Used from my side only, never committed to Nova's public repo. |
| humanizer | MIT | **Into Nova (stage 2).** Its pattern list becomes a final check on Nova's replies. |
| Graphify | Apache | **Into NOSA (stage 6).** A local code map for the Reviewer and for self-coding (stage 12). |
| last30days | MIT | **Into Nova (stage 8).** Its source fetchers become the daily-learning intake. |
| Scrapling | BSD-3 | **Into Nova (stage 8).** The adaptive parser only. The anti-bot / Cloudflare-bypass fetchers stay out: Nova's browser stops at CAPTCHAs (deny list). |
| REA | MIT | Already in Nova. |

## Cua and RAG-Anything (brief from 2026-12-08, checked against the repos on 2026-12-09)

**Cua: borrow the pattern natively; use the sandbox as a separate tool.** Don't adopt the driver as Nova's hands.
- Repo reality:
  - The root license is MIT, and the Spaces apps are FSL-1.1-MIT, both as the brief says.
  - Not in the brief: the driver's own perception crate ships an **AGPL-3.0** detector model. It must not go into Nova.
  - Windows is supported: there are `platform-windows` and `cua-driver-uia` crates and a PowerShell installer.
  - The README's "drives apps without stealing focus" headline is about **macOS**. On Windows, background input exists only through UI Automation patterns, so the brief overstates Windows.
  - The driver itself needs no VM or sandbox.
- Why borrow instead of adopt:
  - Nova already has the eyes (UIA snapshot, numbered marks) and the hands (helper and autopilot).
  - Swapping in a fast-moving monorepo with 1,671 open issues would replace a working layer.
  - The part worth taking is acting through UIA patterns (Invoke, SetValue, Toggle, Select). These need no mouse and no focus, which is exactly "fill the sheet while I keep my mouse". That is stage 9b.
- Sandbox: a throwaway Linux desktop (Docker/QEMU) on the spare laptop, part of stage 12.
  - Nova's self-changes, untrusted GitHub code and Shannon self-attacks run there first.
  - NOSA promotes a change to the real PC only after the tests pass.
  - Nothing runs in Cua's cloud.
- Smallest experiment: in the Linux sandbox, run 5 tasks (open an app, fill a form, edit a doc, install a package, recover from an error) with the gates on, logging success and failure. Then run the same 5 on Windows through UIA patterns.
- Budget: the sandbox VM goes on the spare laptop or the home-lab PC, never on the PC running Nova and the 8B model.
- **Never without you present (deny list):**
  - pay or buy
  - send mail or messages
  - post publicly
  - change passwords, 2FA or security settings
  - UAC/admin prompts
  - installs on the real PC
  - deleting outside the sandbox
  - banking or brokerage pages
  - solving CAPTCHAs
- **Ask every time (confirm list):**
  - submitting any form, homework included
  - signing in
  - opening downloaded files
  - moving files
  - closing unsaved work

**RAG-Anything: adopt it as a separate local service (stage 8b), not inside Nova.**
- Repo reality:
  - MIT license.
  - Ollama, LM Studio and vLLM examples exist, so it runs locally.
  - Flag: Nova runs on **Python 3.14**, and MinerU 3.x stops at 3.13. Inside Nova it could only use Docling. As a sidecar in its own Python 3.13 environment it keeps MinerU.
  - Office files need LibreOffice (stage 10 installs it anyway).
- Models on 8 GB:
  - Embeddings run on the CPU.
  - Figure captioning (a small VL model) and graph extraction (qwen3:8b) run **at night**, one model at a time, while Nova's brain is idle.
  - At question time only the embeddings and the brain run.
  - API mode only with your yes, per document set.
- Trust:
  - Every answer shows the doc, page and figure or table, with quoted text marked as quoted.
  - Graph output never becomes a Nova memory "belief" by itself; it enters as an observation with its source.
- One backbone:
  - Documents go to RAG-Anything/LightRAG.
  - Facts and preferences go to stage 5's beliefs in SQLite.
  - Memory OS's Qdrant/Redis stack isn't added; only its "trust your memory" rule (already in 2.5).
- Smallest experiment: 5 of your CHM PDFs with diagrams and equations, 20 questions with known answers. Compare plain text search, RAG-Anything local and RAG-Anything API on accuracy, citation correctness, time and cost.
- Index budget: measured in that experiment, per PDF, before anything bigger is indexed.

## OpenJarvis (two docs from 2026-12-09, checked against the repo at 7eea87d)

**Updated later on 2026-12-09:** the best of OpenJarvis is copied into Nova (steps S4, S5, S6, S8, S9, S11). Running OpenJarvis as a service is parked. The text below is the earlier analysis.

**Earlier verdict: take everything, on Path B.** OpenJarvis runs as its own service underneath Nova and is adopted in slices after a trial on the spare laptop. Nova keeps its surfaces, personality, gesture core and guardrails. Path A (rebuilding Nova on OpenJarvis) is rejected, as both docs say.

- **License:** Apache-2.0 for the whole repo, with no NOTICE file. Code can be copied into Nova. Each copied file needs a header saying "adapted from OpenJarvis (Apache-2.0), changed for Nova", and the license goes in `licenses/OpenJarvis-Apache-2.0.txt`. Their name is not used for Nova's branding.
- **Python:** OpenJarvis needs `>=3.11,<3.14`, and Nova runs on 3.14. So the service runs in its own 3.13 virtual environment (the same pattern as RAG-Anything in 8b). Only pure-Python modules get copied into Nova itself.
- **The connection between Nova and the service needs no new code for the brain.** OpenJarvis serves `/v1/chat/completions` and `/v1/models`, and Nova's Custom brain in `api_brains.py` already talks to any OpenAI-compatible address. The service binds to localhost or Tailscale only, and its `check_bind_safety` plus an API key stay on.

**Where the docs are out of date about Nova.** Nova already has these, so the matching OpenJarvis piece is compared against Nova's, not added on top:
- Telegram remote: an owner-only bot with voice notes, plus a Cloudflare relay.
- Kokoro voice and whisper.
- Gmail read and draft, and Google Calendar.
- The request log with routing, the live PC monitor, auto-tune and the skills board.

**Code check, OpenJarvis vs Nova** (2026-12-09; read statically. Running OpenJarvis's tests here was blocked by the session's permission check, so its tests are counted, not run):

| | OpenJarvis | Nova |
|---|---|---|
| Own code | 178k Python + 34k Rust + 27k TS ≈ 240k lines | 34k Python + 28k JS ≈ 62k lines (vendor three.js/MediaPipe excluded) |
| Tests | 8,180 Python test functions; 14 CI workflows incl. SAST, installer, desktop | 993 Python + 137 Node tests; 1 CI workflow, full suites on Windows + macOS |
| Typed returns | 71% of functions | 93% |
| Silent `except Exception: pass` | 98 (0.55 per 1k lines) | 21 (0.62 per 1k lines) |
| Files over 800 lines | 30 | 4 (`dashboard.py` is 5,027, `agent.py` 1,364) |
| Pace | 1,440 commits in 10 months, alpha | 118 commits, yours |
| Windows | Linux/Mac first; Windows branches in 8 files; mining not on Windows | Windows first: UIA, SendInput, Office COM, SAPI, Inno Setup |

Module by module, who wins:
- **OpenJarvis better:**
  - SSRF guard: it catches disguised IPv4, IPv6-mapped and metadata hosts, and checks after DNS.
  - Taint labels and the capability policy: Nova has neither.
  - Loop guard: it catches A-B-A-B ping-pong and polling budgets. Nova's `RepeatedStep` only catches 3 identical calls.
  - Scheduler, evals with energy telemetry, the skills standard, and the breadth of connectors and channels.
  - Test volume.
- **Nova better:**
  - Every surface.
  - Windows-native control.
  - Typing.
  - The memory rule: Nova remembers only when asked. OpenJarvis's `FactExtractor` saves facts from **every** turn, so a poisoned email or web page can plant a "fact".
  - Approval gates and the deny list, compared with OpenJarvis's autonomous `operative` agents.
- **About equal:** voice (both use Kokoro and whisper) and silent-error rate.
- **Weak on both sides:**
  - OpenJarvis's injection scanner is regex-only.
  - Nova's `dashboard.py` and `agent.py` are god files.
  - Nova vendors three.js twice, once in `creative/vendor` and once in `ui/circuit/vendor`.

**Why not Path A** (rebuild Nova on OpenJarvis), from the code:
1. **Size:** you'd move 62k lines you know onto 240k lines you don't, and that base changes about 5 times a day. Every upstream release becomes a merge you own.
2. **Windows:** Nova's hands (UIA, SendInput, COM, SAPI) and installer are Windows-native. OpenJarvis is built Linux/Mac first. You'd be porting OpenJarvis to Windows as well as porting Nova onto it.
3. **Its defaults fight your rules:**
   - Auto-memory vs remember-when-asked.
   - Autonomous operatives vs the approval queue.
   - Their PostHog endpoint and leaderboard vs local by default.

   On Path A you would re-fight each of these on every upgrade. On Path B they stay switched off behind the connection to the service.
4. **NOSA stops making sense:** a frozen last-good copy of a foundation that changes every week.
5. **The freeze:** Path A spends months rebuilding rooms, creative, Hand Music, Iris and the Workplace before Nova does anything new.

**What the code check changes:** more of OpenJarvis gets **copied into Nova** (Path C) instead of only called as a service. That covers the SSRF guard, taint, capabilities and loop guard in stage 3, and scheduler patterns in 6c. They're pure Python, Apache-licensed and better than what Nova has. The service (Path B) keeps only the heavy parts: agents, channels, connectors, evals and learning.

**Every module, mapped:**

| OpenJarvis piece | Where in Nova | How |
|---|---|---|
| `security/`: ssrf, credential_stripper, taint, capabilities, injection_scanner, rate_limiter, signing | Stage 3 | Port natively now. For each guard, compare it with the planned source (qorgau injection guard, QuantIAN audit log) and keep the stronger one. Each guard exists only once. |
| `jarvis doctor`, one-command install, self-update UX | Stage 4 | Ideas for Nova's doctor check and installer. Nova-Setup.exe stays the installer. |
| `analytics/` + PostHog | Stage 4 | See "PostHog" below. |
| `memory/` extractor + session compression; `connectors/hybrid_search` | Stage 5 | Compared with the beliefs store. Their extractor feeds observations into it, and the galaxy stays the face. |
| Version pin for the service | Stage 6 | NOSA holds the pinned OpenJarvis version and the last-good Nova. Upgrades are tested events. |
| **Trial** | **Stage 6b** (new) | The spare laptop, after your CHM final. Checklist below. |
| `agents/` (8): morning_digest, deep_research, monitor_operative, orchestrator, native_react, operative, native_openhands, simple; plus the Claude Code and OpenCode runners | 6c slice 1 | Through the service. `native_openhands` (CodeAct runs Python) runs only in the Docker sandbox. `operative` and `monitor_operative` go through the one approval queue. |
| `scheduler/` + `daemon/` + cost calculator + savings tracker | 6c slice 1 | The always-on node on the spare laptop. |
| `bench/` + `evals/` + `telemetry/` (energy_amd, cost, latency) | 6c slice 3 | Settles Hermes vs Qwen with watts and dollars, beside `evaluate.py`'s 7 checks, which stay the gate. AMD readings on the RX 6600 XT are verified, not assumed. |
| `skills/`: agentskills.io format, importer (Hermes, OpenClaw, GitHub), skills `security.py` | 6c slice 2 | Nova skills move to the format. Each imported skill is scanned and must pass the license rule (MIT/Apache/BSD). |
| `learning/` + `traces/`: routing, DSPy optimize, spec search | 6c slice 2 → stage 12 | It only proposes changes. NOSA's locked tests and the 1-day canary decide, the same as self-coding. |
| `connectors/` (~35) | 6c slice 4 | Read-only sources. One Google OAuth. |
| `channels/` (~30) | 6c slice 4 | **Owner-only DMs**, with the same allow-list as Nova's Telegram bot. Channels that post publicly (X, Reddit, Mastodon, Twitch) stay read-only or off, per the deny list. |
| `speech/` (faster-whisper, Kokoro) | Stage 7 | Compared with Nova's current whisper and Kokoro. Taken only if faster or better. |
| `tools/`, `mcp/`, `a2a/`, `workflow/` | 6c slice 4 | Through the service. Nova's tool registry stays the one Nova calls. |
| `engine/` (MLX, Apple Foundation Models, vLLM) | 6c slice 3 | The MacBook becomes a node. |
| `personas/` | 6c slice 1 | Nova's character is stored there as config, and Nova still owns the wording. |
| Tauri desktop + chat GUI | Not taken as a UI | At most a fallback window. The orbit rooms stay. |
| `full-system-access` preset | Never run | Read only. |
| Savings leaderboard + "Mac mini giveaway" | **Not taken** | It sends your name and email to their Supabase. |
| `mining/` (Pearl) | Stage 15 | See "Crypto" below. |

**PostHog: take it, pointed at your own project, off by default.**
- What the code does:
  - ~~Analytics is off until you consent~~ **Wrong for the 1.0.4 release (checked 2026-12-12):** `analytics.enabled` defaults to `true` in its config, its docs say "on by default", and a plain `jarvis serve` sent events to their PostHog about 30 s after one chat. Only the config file turns it off. Nova's own PostHog (S5) was written off by default and is unaffected; the F2 service forces it off (see F2).
  - Events come from an allow-list. Values are dropped if they look like an email, IP, MAC, home path, key or JWT, or are over 200 characters. No chat content is sent.
  - Each install gets one random ID.
  - The default destination is **the OpenJarvis team's** PostHog.
- For Nova:
  - Port `analytics/` (client, events, redaction, consent), Apache-licensed. `posthog-python` is MIT.
  - Point it at **your own** PostHog project, either the free PostHog Cloud tier or self-hosted. Never their endpoint.
  - A Settings toggle, off by default. The project key goes in the stage-3 secrets store.
- Self-hosting needs about 16 GB of RAM (ClickHouse and Kafka), so it fits the spare laptop only if the laptop has that much. Otherwise use Cloud.
- With it off, "by default nothing leaves your PC" stays true. The redaction layer also gets reused on Nova's own request log.

**Crypto: the only crypto in OpenJarvis is the Pearl miner.** There is no trading or exchange code.
- What it is: Pearl is a proof-of-useful-work coin that is mined through LLM inference. Only solo mining exists. Pool support is an empty placeholder, and a future 20% OpenJarvis fee is mentioned.
- Your hardware:
  - The GPU path needs an **NVIDIA H100/H200 with ≥70 GB**. AMD GPUs are listed as unsupported, so the RX 6600 XT is out.
  - The CPU path runs on Linux or macOS arm64, **not Windows**. Their own docs say "≪ 1 share/s… if you want to mine for yield, this isn't the path."
  - You also have to run your own `pearld` node and the `oyster` wallet.
- Plan (**Mac version only**, decided 2026-12-09):
  - Stage 15, as a separate app inside Nova's Mac edition (`macos/`), off by default. The Windows build and Nova-Setup.exe don't have it at all.
  - It runs on the Apple Silicon MacBook with the `cpu-pearl` provider. The experimental `apple-mps-pearl` (Mac GPU) provider is tried only once it is marked stable.
  - Before first start you set up `pearld` (Pearl's node) and the `oyster` wallet on the Mac yourself. Nova checks that both are running and stops there if they aren't.
  - Nova shows the miner's status, power use and temperature, and has a Stop button.
  - Starting it is on the confirm list.
  - Nova only ever knows the payout **address**. The wallet's mnemonic and keys stay in Pearl's wallet, outside Nova.
- Expected earnings on your machines are close to zero, and it costs power and heat. Keeping it Mac-only also keeps the spare laptop free for the always-on node. While the miner runs, the Mac's own Nova brain gets slower because both share the CPU.

**Stage 6b trial checklist** (it touches nothing in Nova):
1. Day 0:
   - Run the one-command install on the spare laptop and `jarvis doctor`.
   - Check that the daemon survives a reboot and the scheduler fires on time.
   - Confirm analytics is off (`analytics.enabled=false`) and the miner is not installed, then watch for 24 h that no PostHog or pool traffic appears.
2. Days 1–5: morning_digest at 8 AM EST beside Nova's briefing, scored on one sheet for correctness, invented facts, voice, cost and watts.
3. Days 2–5: memory extractor on a week of mail and calendar. Check that you can see and delete every entry. Test monitor_operative on something harmless, and deep_research citations.
4. Day 3–4, on the PC: bench qwen3:8b vs hermes3:8b with the AMD energy rail, plus `evaluate.py`.
5. Day 4–5: a Windows install check on the PC, then uninstall if it misbehaves.
6. Day 5: an owner-only Telegram channel to the laptop. Ask for the digest, a memory recall and a reminder.
7. Pass criteria: no invented facts; telemetry understood and off; memory you can delete; a stable week; Windows install survivable; a clear Hermes verdict. **If any trust item fails, adoption pauses.**

**Stage 6c slices** (only after 6b passes, one "go" each):
1. Briefing, scheduling and agents.
2. Skills and trace learning, behind approval.
3. Brain routing, evals and telemetry, plus the MacBook node.
4. Owner-only channels, connectors, tools/MCP/A2A.
5. Doctor and installer plumbing, and the eval scorecard as a standing gate.

The old briefing cron retires after one clean week on the new one.

## Rules for every take

1. **Freeze holds.** A take must replace or upgrade something Nova already has. Anything that would be a new feature is listed under "Parked", not built.
2. Each take is a small port into Nova's style: Python or plain JS, typed, with its own tests. It is not a vendored copy of the whole repo.
3. Each take keeps the original copyright notice: a header line in the file, plus the license text in `licenses/` (as `plip-MIT.txt` does today).
4. Run both test suites after every wave (`node --test`, `pytest`). Commit locally, then report to you. Push and publish only when you say so.
5. Security takes keep the current gates: your own apps, or targets you are authorized to test.
6. **Plain files, open formats** (kepano's "interoperable" principle): what Nova keeps for you stays in Markdown, JSON or JSON Canvas that other apps open, so you can leave Nova or Obsidian any time.

## Decisions (settled 2026-12-08: MIT/Apache/unlicensed only; Alan read-only)

**D1. GPL/AGPL code.** Nova's repo and releases are public, and right now Nova has no LICENSE file.
- Copying GPL/AGPL code means Nova has to be published under AGPL-3.0. Because the source is already public, that would mean adding a LICENSE file and the notices.
- Repos this affects: webbrain (GPL-3), openGym, ArTEX, MiroFish, Ultralytics (all AGPL).
- **My recommendation: stay MIT/Apache.** Every GPL item below has an MIT/Apache source that does the same job, except openGym and Ultralytics, and both of those are parked anyway.

**D2. Repos with no license** (qorgau, QuantIAN, sigyl, llm-instruction-drift, model-x-studio-tron). By default their code is "all rights reserved".
- You said take it anyway, and the plan does.
- Because Nova is public, the code would be redistributed. I'd credit each author in `licenses/` and keep each take small.

## Wave 1: safety and reliability (fits Phase 1–2)

| # | Take | From (license) | Into Nova | Replaces / improves | Size |
|---|---|---|---|---|---|
| 1.1 | Multilingual prompt-injection detector: signature table, severity, per-language labels. Add Vietnamese signatures. | `qorgau/detectors/injection.py`, `engine.py` (none) | new `injection_guard.py`, called by `web_search.py`, `web_tasks.describe`, `gmail_tools` read, Telegram inbound, `news_intel` collectors | Today the only defence is a one-line "untrusted text" label. This adds an actual check: flagged text gets fenced and reported. | S |
| 1.2 | Hash-chained, append-only ledger | `QuantIAN shared/utils/hashing.py`, `ledger.py`, `tests/test_ledger_chain.py` (none) | new `audit_log.py` | Gives the approval queue, Sentry decisions and NOSA Vault actions a tamper-evident history. NOSA's "no self-approval" check reads it. | S |
| 1.3 | Execute guard: a turn that was asked to *do* something cannot end with talk only. It auto-continues up to N rounds, then asks you. | `mercury-agent src/core/execute-guard.ts` (MIT) | `agent.py` autopilot loop | Fixes "said it's done, nothing happened" in autopilot and the coming browser agent. | S |
| 1.4 | Browser request guard: public-address check that blocks `file://`, localhost and LAN admin pages, and private IPs, unless you approve | `mercury-agent src/capabilities/browser/public-request.ts` (MIT); `CLI-Anything browser/utils/security.py` (Apache) as a cross-check | `web_tasks.py` | `web_tasks` currently opens any address. This closes the SSRF-style hole flagged in the audit (F-D7/F-D8 area). | S |

## Wave 2: memory and learning (the core of "learns daily", Phase 4)

| # | Take | From (license) | Into Nova | Replaces / improves | Size |
|---|---|---|---|---|---|
| 2.1 | **Beliefs**: each fact has a confidence from counted evidence for and against; it decays unless re-supported, and is retired, never deleted. Also owner traits (brevity, autonomy, decision style, rhythm). | `mercury-agent src/memory/beliefs.ts`, `claim-match.ts`, `src/core/memory-governor.ts` (MIT) | `memory.py` (new tables, migration in `migrations/`) | Today Nova's remember/forget is flat. This is how Nova's picture of you changes daily without drifting, and NOSA can audit it. | M–L |
| 2.2 | Instruction-drift sweep: the rule-compliance test at conversation depth 0/8/16/24 against the local model | `llm-instruction-drift src/constraints.py`, `run_sweep.py`, `llm.py` (none) | NOSA nightly eval (`tests/drift/` + a `evaluate.py` hook) | The fixed `RULES_REMINDER_AFTER_TURNS = 4` in `agent.py:171` gets tuned from data for whichever model you run. The paper's finding (a plain reminder works best) confirms the current approach. | M |
| 2.3 | Measured tokens/s per GPU: the community benchmark JSON files | `llmfit llmfit-core/data/community/*` (MIT) | `hardware_advisor.py` | Replaces estimated speed with real runs on matching hardware, where data exists for your RX 6600 XT class. | S |
| 2.4 | Fake-desktop eval harness: scripted screens plus scenarios that test the agent without a real PC | `atticus-mac tests/evals/harness.py`, `fake_mac.py`, `scenarios.py` (MIT) | `tests/evals/` for `screen_assist` + `agent.py` | Becomes part of NOSA's locked "golden" tests for self-coding. Without it, screen-assist changes can't be judged automatically. | M |
| 2.5 | Trusted memory: say outright that remembered facts are true, so Nova uses them instead of asking or searching again. They stay "data, not instructions". The same block is written twice in `agent.py`; merge it into one helper. | Memory OS "layer 7" idea (MIT; idea only, one sentence of prompt) | `agent.py:589-592` and `:1203-1206` | The current wording ("use it when it helps") is the weak trust that caused bug #60 (asking for a location Nova already had). | Tiny |

## Wave 3: browser (Phase 7, Muse-style)

| # | Take | From (license) | Into Nova | Replaces / improves | Size |
|---|---|---|---|---|---|
| 3.1 | Page snapshot as numbered controls (`ref_id`) plus visible text; act on the number; verify by re-reading the page | `CLI-Anything browser/.../core/page.py`, `session.py`, `utils/domshell_backend.py` (Apache) | `web_tasks.describe` / `_find` | Today Nova finds elements by fuzzy text match. Numbers are what made Nova's screen vision reliable, and this does the same for the web. Webbrain's documented interface is used as the design reference only (its code is GPL, see D1). | M |
| 3.2 | Readable-page extractor | `mercury-agent src/capabilities/browser/reader.ts` (MIT) | `web_tasks.read`, `news_intel/normalize.py` | One cleaner reader shared by the browser and news. | S |

## Wave 4: app control ("clicking is the fallback")

| # | Take | From (license) | Into Nova | Replaces / improves | Size |
|---|---|---|---|---|---|
| 4.1 | OBS harness | `CLI-Anything obs-studio/agent-harness` (Apache) | `app_control.obs` | Nova's own OBS code covers record/stream/scenes. This adds sources, audio, filters and transitions, each with tests. | S–M |
| 4.2 | Blender + FreeCAD harnesses | `CLI-Anything blender/`, `freecad/` (Apache) | new `app_harness.py`, used by Workplace build-video and teardown | The rough 3D model of a build can be sent to real CAD (export STL/STEP, real dimensions) instead of staying a three.js mock. | M |
| 4.3 | LibreOffice harness | `CLI-Anything libreoffice/` (Apache) | `app_control.make_document` fallback | Word/Excel/PowerPoint files on the Mac and on PCs without Office (COM only works on Windows with Office). | S–M |

Other harnesses (GIMP, Inkscape, Audacity, Kdenlive, Zotero, draw.io, Obsidian and more) are available. Each is added only when you actually use that app.

## Wave 5: voice

| # | Take | From (license) | Into Nova | Replaces / improves | Size |
|---|---|---|---|---|---|
| 5.1 | Silero VAD before Whisper: trims silence and detects end-of-speech | `Handy src-tauri/src/audio_toolkit/` (MIT; the Silero model is MIT) | `whisper_engine.py`, `voice.py` (ONNX, already a dependency through Kokoro) | Nova has no VAD today. This means faster transcripts, no phantom "Thank you." on silence, and cleaner barge-in. | M |
| 5.2 | Fast paste for dictation: one native call instead of clipboard plus Ctrl+V | `openwhispr resources/windows-fast-paste.c`, `macos-fast-paste.swift` (MIT) | Nova's dictation key | Text goes into the focused app without clobbering the clipboard. Needs a CI compile step like the helpers. | S–M |

## Wave 6: Workplace, teardown, Creative (approved items)

| # | Take | From (license) | Into Nova | Replaces / improves | Size |
|---|---|---|---|---|---|
| 6.1 | teardown skill (already approved, Phase 6) | `elvarofficial/teardown` (MIT) | Workplace + Creative | As planned. | M |
| 6.2 | Exploded view: separate/assemble all parts along computed axes, driven by hand | `model-x-studio-tron app/explosion-layout.ts`, `hand-control.ts`, `parts.ts` (none) | `ui/workplace.js` build-video model, `creative/model-build.js` | Today the build-video anatomy is a static list. This makes it the Tron-style pull-apart. | M |
| 6.3 | Sigil accuracy harness: recorded strokes, a per-sigil confusion report | `sigyl recognition/evaluate_sigils.py`, `tracking/record_sigils.py` (none) | `tests/` for `creative/airpen.js` | Nova's recognizer already exists. This measures it, so tuning stops being guesswork. | S |
| 6.4 | Blueprint look for Workplace pictures (your request) | — (Nova's own) | `ui/workplace.css` | Removes the white rectangles. | S |

## Wave 7: map, offline knowledge, paper trading (improve what exists)

| # | Take | From (license) | Into Nova | Replaces / improves | Size |
|---|---|---|---|---|---|
| 7.1 | God's Eye layers Nova lacks: ship AIS, air quality, rocket launches, submarine cables, fire perimeters, drone airspace, quake ripples | `gods-eye-view src/app/layers/*.js` + `DATA_SOURCES.md` (MIT) | `ui/gods-eye.js`, `gods_eye.py` | Same panel, more layers. ALPR-camera and CCTV layers are **not** taken (they would mean watching people). | M |
| 7.2 | Kiwix catalog + collection manifests, update checks | `project-nomad admin/app/services/kiwix_catalog_service.ts`, `collection_manifest_service.ts` (Apache) | `offline_wikipedia.py` | Updates ZIM packs and adds curated collections (medical, how-to, Khan) instead of only Wikipedia. | S–M |
| 7.3 | Pre-trade risk check: PASS/BLOCK per order with reasons, orders checked together | `day-trader-skill trader-risk/check.py` (MIT) | `trading.py` (paper only) | Nova already has sizing and the time-machine. Risk rules are the missing piece. | S |
| 7.4 | Sun-position check for Geo Locate. Given the pin and the photo's claimed date and time, does the sun direction and shadow length match? It adds one more evidence card; it can only confirm or rule out, never find a place by itself. | `mourner/suncalc` (BSD-2, ~300 lines of dependency-free JS) | `ui/locate.js` + `geolocate.py` evidence cards | Geo already lists "sun angle" as a clue, but nothing checks it. | S |

## Wave 8: security tools (behind the existing gates)

| # | Take | From (license) | Into Nova | Replaces / improves | Size |
|---|---|---|---|---|---|
| 8.1 | Rules-of-engagement gate: scope, time window, forbidden actions, signed before a run | `Decepticon` RoE schema + check (Apache) | `shannon_runner.py`, `bughunter.py` | This is the pending task #184. | S–M |

## Wave 9: gesture feel (Alan's code received 2026-12-09 and read; re-checked against main)

Alan's repo is read only (the zip lives in the session scratchpad, never in Nova's repo). Nova gets its own code, written from what was read, with credit to Alan in the file header.

| # | Change | What Alan's code actually does | Nova today | Into Nova | Size |
|---|---|---|---|---|---|
| 9.1 | One pinch detector for every surface: release hold 0.18 s, hand-loss tolerance 0.30 s | `break`: `OPEN_HOLD = 0.18`, `LOST_HOLD = 0.30`. Same hand-size measure as Nova (wrist → middle knuckle), so the numbers carry over as they are. | The grab ends on the first open frame and when the hand leaves (`creative.js:788-795`). Only the pen has a 150 ms grace. Hand Music copies the constants (`handmusic.js:95-96`). | `gestures.js` `createPinch`, used by creative, pen, Hand Music and Holo AR | S–M |
| 9.2 | Wider hysteresis: test 0.42/0.72 against today's 0.35/0.5 | `break`: 0.42/0.72 on wrist → middle knuckle. (liquid-glass's 0.32/0.48 uses wrist → index knuckle, a different measure, so not comparable.) | 0.35/0.5 | `gestures.js` + one setting for the camera test | S |
| 9.3 | A closed fist is never a pinch | `liquid-glass`: curled fingers (≥3 tips nearer the wrist than their middle joints) cancel the pinch | `isPinching` (`gestures.js:20`) never checks for a fist, so a tight fist can count as a pinch | `gestures.js` | Tiny |
| 9.4 | One hologram per pinch, plus a creation cooldown | `shape-creator`: a once-per-pinch flag plus a 1000 ms cooldown | No cooldown | `creative.js` add paths | S |
| 9.5 | Voice picks what pinch does: "move", "rotate", "scale", "spin", shown in the HUD | `3d-model-playground`: `interactionMode` = drag / rotate / scale / animate, switched by buttons and speech | Only "spin it" and "put it on my hand" | `creative_mode.py` commands + `creative.js` grab | M |
| 9.6 | Pose confirmation: a pose must hold for 5 frames before it fires (sigils, palm menu, casting) | `rasengan`: `REQUIRED_CONFIRM_FRAMES = 5`. **Correction to the doc:** rasengan has no palm normal and no charge ramp; it compares heights in the image. The palm-facing test is Nova's own design, added only if 5-frame confirm isn't enough. | The palm menu has a hold; casting doesn't | `holoar.js`, `airpen.js` | S |
| 9.7 | Drag at the object's own depth (no z jump) | `3d-editor`: unprojects the hand point at the object's original z | Check during the build | `creative.js` grab | S |
| 9.8 | Axis lock for precise moves: snap to the direction you move most | `voxel-editor`: world-space axis locking (README; the code is in `index.html`) | Not present | `creative.js` | S |
| 9.9 | Tuned constants in one block, with date and reason | — | Spread over files | `gestures.js` | Tiny |

Not taken, because Nova already has it: swipe-to-spin with a ±12 clamp (`break` has the same), throwing, drop-a-GLB, the fist test, palm anchors and menu, the One Euro filter (better than Alan's EMA).

Post-freeze, verified in the code: `depth` runs Depth Anything V2 Small (`onnx-community/depth-anything-v2-small`, WebGPU) in a worker → 10A #2.

## Already in Nova (nothing more to take)

plip (ported), claude-obsidian (skills), Handy (voice decision; 5.1 is the extra part), VoiceStudio, OpenWhispr, Cap, AppFlowy, OpenProject, Cal, Chatwoot, Open-Generative-AI, open-seo, deep-eye, llmfit (CLI), Edge0, prompt-optimizer (own code, idea only; AGPL), archmancer, Shannon, REA, reverse-api-engineer (RAE), OsintHunter + Sherlock (Footprint), Claude-BugHunter, anatomy (build video), air-pen (Iris pen), ECC, Shadowbroker and God's Eye View (separate apps).

Also already covered, so not re-taken:
- The One Euro filter (`hands-detect`): `creative/gestures.js` already has it.
- The $1-style recognizer (`sigyl`): `creative/airpen.js` already has it.
- The drift "reminder" fix: `agent.py:171`.

## Wave 10: new features (in the build list as stages 13–15 and 17)

These are new features, now part of the build list. Each one still gets the usual test → local commit → report → your "push".

**10A: small, high value**
1. **Kronos** (MIT): candlestick forecast layer in the Trading tab. Paper only, with forecast-accuracy log, never auto-trades.
2. **True depth** (Alan doc P1): Depth Anything V2 small in a worker, so a hologram sits *in* your hand. Pairs with teardown.
3. **Gaze input** (Alan doc P2): look to point, using the face landmarker Nova already loads.
4. **Fingertip air-buttons** for the Workplace / projected board (Alan doc P3).
5. **Clap verb + mouth-open scroll** (Alan doc P6, P8; VISION-1.2 clap wake): hands-busy controls.
6. **Bellingcat OSM link from Geo**: hosted site, clues pre-filled. No self-hosting.
7. **Hand Music second hand**: finger to note, height to octave (Alan doc F12).
8. **God's Eye hand-globe pattern**: zoom-scaled gain, eased camera, point to identify (Alan doc F6).

**10B: bigger builds**
9. **raea** (FSL → Apache): Claude writes the 3D scene, renders a frame, checks it and fixes it, for build-video and teardown. Start when its Windows build is stable.
10. **Fluid hologram materials**: ripple, displace and whirlpool from hand speed (Alan doc P4).
11. **Kalman object tracking** upgrade for camera awareness (Alan doc P10).
12. **Fitness exercise library + rep counting**: body tracking (Alan doc P7). This is Nova's own code; openGym is AGPL, so study only.
13. **screenshot-to-code** (MIT) in the Workplace: picture of a UI → working page.
14. **GPX run replay** on the map (augma-run-visualizer is CC BY-NC: idea only, own code).
15. **Portfolio Theme Library** in the Library (task #130).
16. **Proactive inbox + meeting prep** (task #103).
17. **paperclip-style budgets** for NOSA's Reviewer runs (MIT), once NOSA is running.

**10C: separate apps or models (downloaded only when you say so)**
18. **OmniVoice** (Apache): 600-language voices / cloning for the Roommasters. GPU-heavy.
19. **Duix-Avatar**: a talking avatar video for Nova.
20. **Wan2.1** (Apache): video generation, the 1.3B model fits 8 GB.
21. **Strata** (MIT): try it as a Custom brain at `localhost`. No code; your RX 6600 XT is unvalidated there.
22. **MiroFish** (AGPL): runs beside Nova on news, never inside.
23. **Ultralytics** (AGPL): only as a separate download, or as Nova's own detector. Ask first.

**10D: hardware (when the parts are on your desk)**
24. **RuView** Wi-Fi sensing (task #138).
25. **Radar/LiDAR** (task #139).
26. **ESP32 / house** projects (curious-machines guides, Electronics 101 ideas).
27. **iOS companion app** (task #148; cross-platform-llm-client as reference).
28. **phoneuse** iPhone control (Mac only).

Earlier parked items also go here, in your order when the time comes: kanban, grid, onboarding, GPU swap.

### Not to do
- **Tails**: a separate OS for borrowed machines, outside Nova.
- **Revern**: paid and closed; Geo already does this locally.
- **Refused for Nova: abliterated models, Heretic, and chaining an uncensored model into Claude.** Nova's approval gates, Sentry and evaluate.py safety checks rely on a brain that can refuse.

## Skipped (no useful code for Nova)

- **Runtimes used as-is:** ollama, llama.cpp, airllm, pgvector, anthropic-sdk-python.
- **Rust engines or tooling:** obscura (Edge does the job), kiri.
- **Course projects:** Pico-LLM, BDAD, 404Notfound, the rest of QuantIAN, sigyl-CloudnML, Adversarial-ML.
- **Kazakh-only NLP or empty repos:** qaz-core, qaz-bench, aqyl.
- **No code to take:** BlueTeam-Tools (a list); AiSOC (AGPL; SOC platform); ArTEX (AGPL; Shannon already covers it); LunaTranslator (GPL; screen reader covers it); nus-desktop; friday-tony-stark-demo and model-x's UI kit (Nova already does more); cv_gesture_recognition, cube_cv, object_detect_cv (Nova's versions are ahead).
- **Refused:** airgorah (Wi-Fi attack tool, outside the "your own apps" boundary).

## Order and size

| Wave | Size |
|---|---|
| 1 | S×4, about one session |
| 2 | M–L, two sessions; 2.1 is the big one |
| 3 | M |
| 4 | M |
| 5 | M |
| 6 | M |
| 7 | M |
| 8 | S–M |
| 9 | S–M, one session. Can run first: it is pure feel and low risk. |

Each wave ends with a local commit, a test report and your "push". 6.4 and the small held fixes (OmniRoute text, flaky creative test) can ride along with Wave 1.

## Obsidian stack (your list from 2026-12-10, licenses checked the same day)

Licenses were read from each repo's LICENSE file. Star counts are the ones in your list. "App" means a theme or plugin you install inside Obsidian from its official community list, with the version pinned; Nova doesn't ship it. Nova never installs Obsidian plugins from anywhere else.

**Capture:** the Web Clipper, clipper templates, Defuddle and tidy. **Organize:** kepano's vault, Categories and Bases, templates, Knap and the importer. **Think:** wikilinks and the graph, Canvas, Mermaid diagrams and maps. **Write:** Minimal, Flexoki, Hider and Serenity. **Agent:** obsidian-skills, the CLI and headless sync, the API and the sample plugin. **Extend safely:** the releases registry, plus the eslint and stylelint configs. **Leave any time:** plain Markdown and open formats.

### @obsidianmd (official)

| Repo | License | Verdict for Nova |
|---|---|---|
| obsidian-skills (57,660) | MIT | **Take, S6.** Installed into Claude Code next to claude-obsidian. |
| obsidian-releases (24,061) | registry | **Rule.** The only source for Obsidian plugins and themes, with versions pinned. Too many plugins makes the vault fragile. |
| obsidian-clipper (5,850) | MIT | **F16a.** You install the browser extension; Nova matches its note format. |
| pele (5,015) | MIT | **Idea.** Fast Mermaid rendering, for when the Library shows notes that contain diagrams (Nova, NOSA, Shannon). Check the fit first. |
| obsidian-sample-plugin (4,839) | MIT template | **Skip for now.** Nova writes plain files, so no plugin bridge is needed. This is where to start if that ever changes. |
| jsoncanvas (4,090) | MIT | **F16c.** The open Canvas format for the Library, galaxy and idea maps. |
| obsidian-api (2,365) | types | **Skip.** Only needed for a plugin bridge. |
| obsidian-help (2,114) | docs | **Idea.** obsidian-skills already brings the rules; the help pages are the source when an answer needs one. |
| obsidian-importer (1,941) | MIT | **App.** Brings Apple Notes, OneNote, Evernote and Notion into the vault; run it inside Obsidian. |
| knap (707) | MIT | **Idea.** Batch notes from JSON/CSV (courses, workouts, ideas); only if a real batch comes up. |
| obsidian-developer-docs (579) | docs | **Skip.** Plugin bridge only. |
| obsidian-maps (547) | MIT | **F16d.** Place notes on a map, verification only. |
| obsidian-translations (479) | | **App.** Vietnamese interface, if you want it. |
| obsidian-sample-theme (287) | | **Skip.** |
| obsidian-headless (261) | no license file | **F16f, decision only.** |
| eslint-plugin, obsidian-workflows, stylelint-config, wordgard, pdfjs | | **Skip.** Plugin and theme publishing tools, or internal. |

### @kepano (Steph Ango)

| Repo | License | Verdict for Nova |
|---|---|---|
| defuddle (10,317) | MIT | **Take, S12.** The main-content step of the shared page reader. (defuddle-cli has moved into it.) |
| kepano-obsidian (6,946) | MIT | **F16b.** The layout to start from; adapt it to your vault rather than copy it. |
| obsidian-minimal (5,910), minimal-settings, hider, serenity | MIT (Minimal) | **App.** Calm reading and writing in Obsidian. |
| flexoki (3,903), flexoki-obsidian | MIT | **App, plus a reference.** The palette may inform S13 reading surfaces; Nova's gold brand stays. |
| 40-questions (1,991) | no license file | **F16e.** The idea only. |
| clipper-templates (1,608) | MIT | **F16a.** One template per site (YouTube, GitHub, articles, reels). |
| obsidian-geocoding-properties (9) | MIT | **F16d.** Coordinates for places, never for people. |
| interoperable (108) | essay | **Rule 6** in "Rules for every take". |
| tidy, list-to-table, aloha, highlights-sidebar, permalink-opener, minimal-publish, system-dark-mode, advanced-appearance | | **App or skip.** Small conveniences in Obsidian itself. |
| flexoki-neovim, flexoki-sublime, farcaster theme, slashpackaging | | **Skip.** Not about Nova or the vault. |

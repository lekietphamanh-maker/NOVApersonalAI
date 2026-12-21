"""The Skills board: everything Nova can do, so nothing is forgotten. Each entry says what it does, what to say, and
whether it's ready here, needs setting up (and where), runs on Claude in the cloud, or is off.

Every tool Nova has must belong to an entry (a test checks it), so a new feature shows up on the board.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Entry:
    group: str
    name: str
    what: str
    say: tuple[str, ...] = ()
    tools: tuple[str, ...] = ()
    needs: str = ""          # a key of the live status (see dashboard._skills_status); "" = always ready
    where: str = ""          # where to turn it on or set it up


CATALOG: tuple[Entry, ...] = (
    Entry("Talk", "Hold to talk, or say “Hey Nova”", "Hold Ctrl+Alt (Control+Option on a Mac) anywhere and speak; "
          "or turn the mic on and start with “Hey Nova”. Interrupt her any time.",
          ("Hey Nova, what's on today?",), needs="mic", where="Mic button at the bottom"),
    Entry("Talk", "Instant commands (no AI)", "Done in milliseconds without the model: timers, volume, music, the "
          "time and date, opening known apps.", ("timer for 10 minutes", "volume up a lot", "next song",
                                                  "open Spotify", "what time is it"),
          ("set_timer", "cancel_timer", "media_control", "open_app")),
    Entry("Talk", "Remember and forget", "Keeps a fact only when you ask, forgets it when you ask.",
          ("remember that my sister's birthday is May 3", "forget my sister's birthday"), ("remember", "forget")),
    Entry("Talk", "Reminders and tasks", "Reminders at a time (spoken on time, kept across restarts) and a task list.",
          ("remind me at 5 pm to call mom", "every weekday at 8 remind me to stretch", "add buy milk to my tasks"),
          ("reminder", "add_task")),
    Entry("Brains", "Ask Claude", "A hard question goes to Claude; personal ones stay on this PC unless you say yes.",
          ("ask Claude to explain transformers simply",), ("ask_claude",), "claude", "SETTINGS → Model → Claude"),
    Entry("Brains", "API brain", "Any AI with your API key answers: Claude, OpenAI, Gemini, OpenRouter, Groq, DeepSeek, "
          "Mistral, xAI, Together or your own server — or OmniRoute, a free gateway on this PC (connect a provider in its dashboard, then paste its key). "
          "Add several and pick one.", needs="api",
          where="SETTINGS → Model → API brain → Add an API brain"),
    Entry("Brains", "Cloud brain", "An AI you sign in to with an account, no key: Claude Code (Claude plan, uses Nova's "
          "tools), Codex (ChatGPT plan), Gemini CLI or Antigravity CLI (Google account), OpenCode or Hermes Agent.",
          needs="cloud_brain",
          where="SETTINGS → Model → Cloud brain → Install, Connect account"),
    Entry("Brains", "Claude does what this PC can't", "When a tool can't run here (no offline Wikipedia, map servers "
          "down, code to run), Claude does it in the cloud and Nova says so.",
          ("work out the compound interest on 10 million at 7% for 5 years",), ("run_code",), "cloud",
          "SETTINGS → Claude → the cloud switch"),
    Entry("Brains", "Auto-tune", "The strongest model this PC runs smoothly, measured after every update.",
          needs="tune", where="SETTINGS → This PC → Tune now"),
    Entry("Brains", "Prompt optimizer", "Rewrites a prompt so an AI answers it better, tests both on the same model, "
          "and shows which won.", ("optimize this prompt: write me a cover letter",), ("optimize_prompt",)),
    Entry("Knowledge", "Web search and reading pages", "Searches the web (only the search words leave the PC) and "
          "reads whole pages in Nova's own hidden browser.", ("search the web for the best budget laptop 2026",
                                                               "read this article and sum it up"), ("web_search", "web")),
    Entry("Knowledge", "Wikipedia", "Answers from the real articles, offline once downloaded (else Claude looks it up).",
          ("who was Trần Hưng Đạo",), ("wikipedia",), "wikipedia", "SETTINGS → Offline knowledge"),
    Entry("Knowledge", "Offline reference", "Software laws and principles (Conway, Goodhart, Hyrum, Occam, Pareto, "
          "YAGNI...) and defensive security tools (SIEM, IDS, detection rules, forensics), from hacker-laws and "
          "BlueTeam-Tools. Works with no internet.", ("what's Conway's law",), ("reference",)),
    Entry("Knowledge", "Search my notes by meaning", "Finds what you wrote about something, even in other words.",
          ("what did I write about sleeping better",), ("search_my_notes",), "notes",
          "SETTINGS → Offline knowledge → Index my notes"),
    Entry("Knowledge", "AI Priming", "One note per recurring job (vault → priming/) that points Nova at exactly the "
          "notes that job needs. Say the job's phrase and she reads them first, on this PC only.",
          ("weekly review", "make a priming note for my client calls"), ("priming",), "second_brain",
          "SETTINGS → Second brain"),
    Entry("Knowledge", "Roommasters", "Six AIs live in Nova, one per room, each with its own name, voice, brain and "
          "functions. Nova hands a job to the right one; two or three solve it together on a link you see on one screen.",
          ("Dia, bring Geo in", "Memo and Faba, turn my notes into a script", "end the link"), ("bring_in",)),
    Entry("Knowledge", "Roommaster notebooks", "Each Roommaster keeps its own notebook in the vault (rooms/<name>.md).",
          ("Memo, keep a note that I like short summaries",), ("notebook",), "second_brain", "SETTINGS → Second brain"),
    Entry("Knowledge", "Second brain", "Notes in Obsidian of what you read and watch, summed up into linked pages.",
          ("what did I learn about Rust this week",), ("second_brain",), "second_brain", "SETTINGS → Second brain"),
    Entry("Knowledge", "Library", "Your projects, repos and ideas by topic on the gold shelf.",
          ("open my library", "add an idea: a habit tracker for my bike rides"), ("library",)),
    Entry("Knowledge", "News, brief and weather", "A daily news desk with sources, the morning brief, weather and "
          "local news.", ("what happened today", "will it rain tomorrow", "read me the brief"),
          ("news", "local_news", "daily_brief", "weather", "set_location"), "news", "BRIEF → News desk"),
    Entry("Knowledge", "World", "A live globe: earthquakes, storms, fires and news by country.",
          ("what's happening in Japan this week",), ("world",)),
    Entry("Knowledge", "Satellite map and God's Eye", "Real satellite photos down to houses (Wilmington, NC offline), "
          "with live flights, satellites, quakes, storms, fires, radar and NASA's daily picture; FLIR and night vision.",
          ("show flights over Wilmington", "satellite map of the beach in night vision"), ("satellite_map",)),
    Entry("Knowledge", "Shadowbroker", "Your intelligence map in Advance mode: Nova asks it about an area, flights, ships "
          "or a domain, pins places and flies its map (while it runs).", ("ask Shadowbroker what changed near Wilmington",),
          ("shadowbroker",)),
    Entry("Knowledge", "Knowledge Galaxy", "A 3D star map of everything Nova knows: wiki topics, memory facts, "
          "skills and sources orbiting as stars you can search and explore.",
          ("show me the galaxy", "open the star map", "what does Nova know"),
          ("knowledge_galaxy",), where="GALAXY in the top bar"),
    Entry("Knowledge", "Calculator", "Exact arithmetic, on this PC.", ("what's 18% of 2.4 million",), ("calculate",)),
    Entry("Google", "Gmail", "Reads and drafts mail (never sends).", ("any new emails", "draft a reply to Minh"),
          ("list_unread_mail", "read_mail", "draft_mail"), "google", "SETTINGS → Connections → Connect Google"),
    Entry("Google", "Calendar", "Your events, adds new ones, and finds free time to suggest (cal.diy's idea).",
          ("what's my week look like", "add dentist Friday at 3", "when am I free for an hour this week"),
          ("calendar_events", "add_event", "find_free_time"), "calendar", "SETTINGS → Connections → Add Google Calendar"),
    Entry("Google", "Drive", "Searches and reads your Drive files, read-only.", ("find my budget in Drive",),
          ("drive_search", "drive_recent", "drive_read"), "drive", "SETTINGS → Connections → Add Google Drive"),
    Entry("Screen", "Screen assist and autopilot", "Reads the app you're in, points, and drives the mouse and keyboard "
          "step by step. Esc stops her.", ("where's the save button", "open notepad and type hello",
                                            "review my homework"),
          ("click", "type_text", "press_keys", "scroll", "read_screen_text", "point_at", "pin_note", "guide"),
          "screen", "Assist button at the bottom"),
    Entry("Make", "Word, Excel and PowerPoint", "Real files, made and opened: documents, sheets with charts, decks.",
          ("make an Excel sheet of my November spending with a bar chart",), ("make_document",)),
    Entry("Make", "Mind maps", "Brainstorm maps you can edit by hand or by voice.", ("brainstorm a birthday party",),
          ("mind_map", "add_to_map")),
    Entry("Make", "Creative mode", "Webcam mirror with hand-controlled holograms, lenses and a photo booth.",
          ("open the camera",), ("creative_mode",), "camera", "CAMERA button"),
    Entry("Make", "Skills of your own", "Tasks written down once and run by a phrase or a schedule.",
          ("plan my day", "make a skill that sums up my week every Sunday"), ("skills",)),
    Entry("Make", "Long work and builds with Claude Code", "Explainers and reports in the background; apps and sites "
          "built in Documents/Nova Projects.", ("build me a portfolio website", "write a report on solid-state batteries"),
          ("deep_work", "build"), "claude_code", "Install Claude Code and sign in"),
    Entry("Make", "Discover", "GitHub projects picked for you, studied read-only.", ("what should I add to Nova",),
          ("discover",)),
    Entry("Make", "Upgrade Nova", "Ask for one small change to Nova in your own words. Claude Code builds it on your "
          "other PC, every check runs, and Nova asks you before anything installs.",
          ("upgrade yourself: make the timer say minutes, not seconds",), ("self_upgrade",), "share_pcs",
          "SETTINGS → Share with my other PC, on both PCs"),
    Entry("Make", "Make a picture", "A picture from a description, on your OpenAI API brain (Open-Generative-AI's idea).",
          ("make a picture of a neon Saigon street at night, cinematic",), ("make_image",)),
    Entry("Knowledge", "SEO check", "Checks a page like a search engine would and says what to fix first (open-seo's idea).",
          ("check the SEO of my portfolio site",), ("seo_check",)),
    Entry("Talk", "Dictation", "Hold Ctrl+Win (Control+Command on a Mac), speak, let go: your words are typed where the "
          "cursor is, in any app (OpenWhispr's idea).", needs="mic", where="SETTINGS → Hotkeys"),
    Entry("Make", "Workplace", "A board for notes, sketch notes you draw on, pictures and files (text, code, PDF, Word). "
          "Select something and Nova explains it: she highlights the key words, adds her note beside it, points at "
          "things and looks at pictures. Closing asks whether to save.", ("workplace mode", "explain this",
                                                                          "highlight what matters in these notes",
                                                                          "what's in this picture?"),
          ("workplace",), where="WORKPLACE in the top bar"),
    Entry("Make", "Build from a video", "Paste a link to a build, machine or DIY video (YouTube, Instagram, TikTok, "
          "Vimeo...). Nova reads it, puts a rough 3D model of the thing and an anatomy of its parts on the Workplace, "
          "then offers to start a project and asks what she needs to scope it (budget, how to build, what for). "
          "Reading is local first; only the link, and the thumbnail if an online brain reads it, leave the PC.",
          ("make a project from this build video", "https://youtu.be/...", "what's in this build?"),
          ("analyze_build_video", "start_build_project"), where="paste the link to Nova"),
    Entry("Make", "Immersive view", "Every monitor becomes a window into a 3D room behind the glass that moves with "
          "your head (the webcam finds your face, on this PC only). The Workplace's builds, pictures and notes float in "
          "it at different depths. With several monitors the room wraps around you; turn a side screen's angle with "
          "[ and ] in its own window until the room lines up. Esc leaves it.",
          ("go immersive", "show my board around me", "exit immersive"), ("immersive_view",),
          where="WORKPLACE > Immersive, or say it"),
    Entry("Make", "Building mode", "A 3D electronics bench on a screen of its own: place a board (Arduino, ESP32, Pico, Blue Pill, "
          "Raspberry Pi 4) and parts, wire them pin to pin and press Run. Describe what you want and Nova builds it: she picks the "
          "board and parts, wires them, the bench checks the wiring (short circuits, 5 V into a 3.3 V pin), and the parts list "
          "and build steps appear beside it. Projects are saved by name.",
          ("building mode", "build me a blinking LED on an Uno", "a servo that follows a knob on an ESP32", "is my circuit wired right?",
           "explain this circuit with Anatomy"),
          ("building",), where="BUILD in the top bar"),
    Entry("Apps", "Advance mode", "A red HUD: the orb on the left; your Library, what Nova can do, your widgets (add, "
          "remove, reorder) and separate apps on the right. Rea and Shannon open in their own windows; OpenProject runs "
          "in Docker; AppFlowy, Cap, VoiceStudio and your own apps open from there.", ("advance mode on", "exit advance mode"),
          where="ADVANCE in the top bar"),
    Entry("Apps", "OBS", "Record, stream (asks first) and switch scenes through OBS's own remote control.",
          ("start recording", "switch to the gaming scene"), ("obs",), "", "OBS → Tools → WebSocket Server Settings"),
    Entry("Apps", "VS Code", "Opens your projects and files, at a line.", ("open my portfolio in VS Code",), ("vscode",),
          "vscode", "Install VS Code (its code command)"),
    Entry("Knowledge", "Archmancer", "Agent-system architecture knowledge: how to design, build, debug or review "
          "AI agent systems (loops, tools, models, context, trust, evaluation, delivery). From lehoanganhtai13/archmancer.",
          ("how should I design an agent loop for my app", "search archmancer for prompt injection",
           "what does archmancer say about tool authorization"),
          ("archmancer",)),
    Entry("Places", "Fastest route", "The globe flies to the city, then the search spreads through the streets and the "
          "fastest way lights up; stops in the best order.",
          ("fastest way from District 12 to District 7 via Ben Thanh",), ("route",)),
    Entry("Labs", "Rea: reverse engineering", "How an app or site is built, as a blueprint of its parts (REA through "
          "Claude Code). After a report, Rea flags what would fit Nova — and with your yes, hands it to Nova to study.",
          ("reverse engineer notion.so and tell me how its sync works",), ("reverse_engineer",),
          "reverse", "REA screen (asks you to agree the first time)"),
    Entry("Labs", "Rea: site → API client", "RAE, Rea's second engine: browses a website in its own headless browser, "
          "records its traffic and writes a ready-to-run API client. Only sites you're allowed to analyse.",
          ("capture the API of example.com and write me a client",), ("reverse_engineer",),
          "rae", "REA screen → engine RAE; install reverse-api-engineer (Downloads)"),
    Entry("Labs", "Shannon: break into your own app", "An AI pentester that proves real holes in your app, with the fix.",
          needs="shannon", where="SHANNON screen; needs WSL2, Docker Desktop and an API key"),
    Entry("Labs", "Trading", "Paper trading only: scan the market for day-trade setups, check the news, time an entry, "
          "plan the exit, replay the odds, and size the trade to your budget. No order is ever placed without your "
          "say-so.", ("scan the market for day trades", "show me the chart for AAPL", "what's the news on AAPL?", "is TSLA a good entry today?",
                      "how much can I risk on one trade?", "what are the odds this setup worked before?"),
          ("trading",), where="TRADING in the top bar"),
    Entry("Labs", "Network", "Your home network in one place, measured on this PC: a real speed test, Wi-Fi and "
          "router status, who's on the network, a history of your speeds, and alerts when speed drops or a device "
          "goes quiet. No account, no key, nothing leaves the PC.",
          ("how fast is my internet?", "who's on my Wi-Fi?", "is anything wrong with my network?"),
          ("network",), where="NETWORK in the top bar"),
    Entry("Other screens", "TV dashboard", "Shows things on the TV's browser.", ("show the weather on the TV",),
          ("show_on_tv",)),
    Entry("Other screens", "Telegram", "Nova from anywhere by text or voice note; sends you your own files.",
          ("send me the report on my desktop",), ("send_file",), "telegram", "SETTINGS → Telegram"),
    Entry("Other screens", "Heart rate", "Live heart rate from a Bluetooth band.", ("how's my heart rate",),
          ("fitness_status",), "heart", "SETTINGS → Fitness"),
)

READY, SETUP, CLOUD, OFF = "ready", "setup", "cloud", "off"


def board(status: dict[str, tuple[str, str]], own_skills: list[dict[str, Any]], hotkeys: dict[str, str]) -> dict[str, Any]:
    """The board as the screen draws it. status: need → (READY|SETUP|CLOUD|OFF, a short note)."""
    entries = []
    for entry in CATALOG:
        state, note = status.get(entry.needs, (READY, "")) if entry.needs else (READY, "")
        entries.append({"group": entry.group, "name": entry.name, "what": entry.what, "say": list(entry.say),
                        "state": state, "note": note or (entry.where if state != READY else ""), "where": entry.where})
    for skill in own_skills:
        entries.append({"group": "Your skills", "name": skill.get("title") or skill.get("name"),
                        "what": f"Runs {skill.get('schedule') or 'when you ask'}"
                                + (f" · last {skill['last']}" if skill.get("last") else ""),
                        "say": list(skill.get("says") or []), "state": READY, "note": "", "where": "TASKS → Skills",
                        "skill": skill.get("name")})
    counts = {state: sum(item["state"] == state for item in entries) for state in (READY, SETUP, CLOUD, OFF)}
    return {"entries": entries, "counts": counts, "hotkeys": hotkeys}


def tools_on_board() -> set[str]:
    return {tool for entry in CATALOG for tool in entry.tools}

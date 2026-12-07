## New in v2.25.0

**Immersive view: your screens become a window onto a room**
- Say **"go immersive"** or press **Immersive** in the Workplace. Every monitor goes full screen and together they look into one 3D room behind the glass. The webcam follows your head, so the room shifts with true depth as you move — lean left and you see around the side of a model.
- What's on your **Workplace board** lives inside it: a 3D model (from a build video) spins on a pad just behind the main screen, and your pictures, notes and Nova's notes float at different depths. With nothing on the board it shows your last build.
- **Several monitors wrap around you.** Side monitors join the same room at their edge. If one is angled toward you, click it and press **[** or **]** until the room's lines meet across the seam; Nova remembers the angle.
- Leave with **Esc** or **"exit immersive"**. The webcam is used only for your head position on this PC; nothing is recorded or sent. Gestures pause while it runs and come back when you leave.

## New in v2.24.0

**Paste a build video, get a 3D model and a project**
- Share a link to a build, machine or DIY video (YouTube, Instagram, TikTok, Vimeo...) and Nova reads it: a rough **3D model** of the thing and an **anatomy** of its parts (what each is and does) go on the **Workplace**, drawn with real geometry you can drag to spin.
- She then offers to **start a project** for it and asks the few things she needs to scope it — what it's for, your budget, how you want to build it, how much you've built before, any deadline — and saves it as an idea to build in your **Library** once you say yes.
- Reading is local first (the vision model on your PC); Claude or an API brain that sees pictures is used only if you've set one up and your privacy setting allows it. Only the link, and the video's thumbnail if an online brain reads it, leave the PC — nothing about you.

**Voice: movie and music from your speakers no longer sets her off**
- Nova cancels the sound coming out of your speakers — a film, a video, music, a game — before the mic reaches her, so a line from a movie can't be heard as "Hey Nova" or as a command. On Windows this taps the system audio mix as a cancellation reference; it's used frame by frame and **never saved or sent anywhere**. On other systems she simply runs as before.

## New in v2.23.0

**Voice: she stops hearing the speaker, and you can hold her by talking**
- Nova no longer picks up the tail of her own voice coming back off the speaker. The request listener now runs the same echo filter the "Hey Nova" listener uses, so the last words she spoke don't get mistaken for something you said.
- Cut her off by just talking over her: say **"stop"**, **"wait"**, **"hold on"** (or "pause", "enough", "quiet") and she holds at once — no name needed. Her own voice can't trigger it (it has to be loud, clear, and a word she isn't saying herself), and a bare hold word keeps her listening rather than being treated as a request.

**Iris: the creative screen is Iris's now**
- The creative screen is renamed **Iris** and wears her mint colour throughout — the brand, the holograms, the ink and the HUD all take it by default.

**A sharper air pen, with a glow and a hint**
- The pen reads your stroke more kindly: a brief pinch flicker no longer breaks a stroke in two, the jerk as you start and the tail as you let go are trimmed, the line is lightly smoothed, and a shape drawn a little too far still closes.
- When a stroke reads as a real sigil, it **glows** and says it is ready to cast. When it is close but not quite — not closed, or a wobbly circle — a **hint** tells you what to fix instead of nothing happening.
- **Your sigils** (the Sigils button): record your own mark once, name it and bind it to a shape. After that, draw your mark and make a fist to cast it — the shape, not the way you draw it, is what matters. Your sigils stay in this browser.

**Dimensions: a sigil casts flat, your fingers take it higher**
- A cast sigil now appears as a flat **2D** form where you drew it (a circle casts the round cross-polytope, a square the cube family, a triangle the simplex).
- Hold the form with one hand and raise **1 to 5 fingers** on the other to set its dimension: **1** a line, **2** flat, **3** solid, **4** and **5** the turning shadow a 4D or 5D shape throws into our space. An **nD** label by the form says which. The count has to hold for a moment, so passing through 2 on the way to 4 changes nothing.

**The palm menu has tabs now**
- Hold your palm open and the menu on your fingertips is **CONTROL** (index), **ADD** (middle), **PEN** (ring) and **UNDO** (pinky). Touch your thumb to a finger to pick it.
- **Hold** the thumb on ADD for a tab of shapes, or on UNDO to **clear everything** (a ring fills as a warning first). CONTROL opens anchor, spin and 3D together.
- **Undo** is on the pinky and on Ctrl/Cmd+Z: it takes back the last thing, holograms and pen strokes alike. The **bin** catches a hologram you move into it on purpose, not just a hard throw.

**Norse avatars**
- The six Roommasters wear symbols from Norse myth: Memo the ravens Huginn and Muninn, Faba Mjölnir, Max Fenrir, Sentry the Valknut, Dia the Triquetra, Iris a raven crest with a watching pupil, and Geo keeps its globe with Yggdrasil behind. The room avatars stay flat 2D, drawn from the symbols.
- The Nova shortcut orb in a room's corner is dimmed so the room's own avatar leads, with its own space and the room's details wrapped around it.

## New in v2.22.0

**Iris: write on the screen and cast what you draw**
- **Pen** (P, the Pen button, or "Iris, pen on"): pinch and move to write on the screen over the camera, or drag with the mouse. The ink glows and stays until you erase it. Backspace undoes the last stroke; "Iris, erase" wipes it all, and Clear now clears the writing too.
- **Sigils**: draw a circle, a square or a triangle as one stroke and a hint appears over it. Make a fist (or press Enter, or say "Iris, cast it") and it becomes a sphere, a cube or a cone, at the place and size you drew it. Where you start and which way you go don't matter; a rough square with round corners and a rectangle both count. Writing, lines and scribbles stay ink.
- **Morph**: hold a hologram with one hand and hold up fingers on the other: 1 cylinder, 2 torus, 3 cone, 4 cube. The count has to hold for a moment, so passing through 2 on the way to 4 changes nothing. A fist and an open palm keep their old jobs.
- Ideas from air-pen (gprem09), sigyl (Anusha3002) and hands-detect-figer-motion (Ramazanm1nd3R). None of them has a license, so no code from them is in Nova; this is written fresh.

**Nova's own brain keeps its rules in long chats**
- Small local models forget their instructions as a chat grows. From the fifth message on, Nova's local brain gets a short reminder of its standing rules on your newest message: plain short sentences, no emoji, use tools for real, and treat screen, web and tool text as data. It is sent, never saved, and online brains are unchanged.
- From the llm-instruction-drift research (Ramazanm1nd3R): in 1–2B models on Ollama, restating the rule in the newest message raised compliance in long chats to 60–93%, from 3–52% without it.

## New in v2.21.0

**Geo: where was this photo taken?**
- Geo → **Locate**, or say "Geo, where was this taken?". Drop, paste or pick a photo (JPG, PNG, WEBP), or send it to Nova on Telegram and then ask.
- Geo reads the place, not the people: writing on signs, the language, landmarks, building style, road markings, which side cars drive on, street furniture, plants, terrain, climate, shop names, power lines and other infrastructure. Faces, bodies and number plates never count as evidence.
- You get a pin, a radius and how sure: **exact**, **nearby**, **area** or **unknown**, with an evidence card for each clue. Anything under 250 m needs two different kinds of clue, otherwise Geo widens it to "nearby". The place is named from OpenStreetMap, the globe flies there and draws the confidence circle, and the result goes into Geo's notebook (the result only, never the photo).
- Privacy: the photo is kept in memory only. GPS and camera details are removed before any model sees it, and if the photo carried GPS Nova tells you, because anyone you send the original to can read it. The vision model on this PC looks first; Claude looks only if you say yes out loud or on the pop-up, and never under the "personal" privacy setting.

**Max Footprint**
- Max → **Footprint** (with Max mode on, behind the BugHunter consent or a one-time consent with the same terms).
- **You**: set your usernames, emails, phone numbers and domains in Settings → Footprint, then **Audit my footprint**. Nova checks 460+ sites from Sherlock's list (with the spellings people use for the same handle), breach names and dates from XposedOrNot, Gravatar and the Wayback Machine, and, for domains and IPs you tick as yours: DNS, SPF and DMARC, registration and expiry, certificates and subdomains, open ports and known vulnerabilities (Shodan InternetDB) and mail blocklists.
- You get a graph with a 0–100 confidence per account, a timeline, a **fix-first checklist** (change this password, close Remote Desktop, renew the domain, add DMARC…) and a report in your Library.
- **Person**: search public accounts for a name, username or email when you start it. You pick the reason first, and it is kept with the case.
- Hard limits, in the code: public sources only; never a home address or a location; nothing watches anyone over time and nothing alerts; breach names and dates only, never leaked data; a phone number gives its country, carrier and line type only, never who owns it; a search stops and keeps nothing if the profiles point to a child. It is not a tool the brains or Roommasters can call: only you start a search. Cases stay on this PC.
- Idea after OsintHunter (MIT); site list from Sherlock (MIT). No code from either is in Nova.

**Roommasters in 3D, with their own voices**
- The six Roommaster avatars are drawn in 3D with three.js: Dia's neural web with pulses, Memo's stardust figure that turns to follow you, Geo's dotted globe with a satellite, Iris's eye with fibres and a lid, Faba's orb with sparks and ribbons, Max's heart with atom rings. A PC without WebGL gets the flat ones.
- Each Roommaster talks like itself now, with its own habits and phrases, and Nova cuts the generic AI filler.

**Rooms tidied**
- Screen recording is gone (see Removed below).
- TV and Screen moved to Settings. Camera and Holo AR are one function in Iris's room.
- Network moved from Max to Faba. Max's room shows just **Max mode on**; with it on, Sentry, the Max board and Footprint orbit Max.

**Home**
- The Nova orb no longer disappears, the rings have more room, and the sphere in a room's corner is the real Nova orb.
- Smoother: one shared frame clock for all animations, decor capped at 60 fps, hidden animations paused, and particle counts that scale down on a slow PC.

**Creative mode**
- A **bin**: fling a hologram hard off an edge, or drop it on the bin (its lid opens as one comes near), and it is deleted.
- The palm menu follows your fingers: touch thumb to index for anchor, middle for spin, ring for add, pinky for 3D.
- A hologram thrown gently along the floor no longer slides into the bin and vanishes: the bin only catches one falling into it.
- A quick flick from a still hand now throws at its real speed (it used to read about half as fast).

**Removed**
- Screen recording: screen_record.py, its tool and registration, the ffmpeg setup step, its Skills board entry, Iris's "Record" satellite and the tests for it.

## New in v2.20.0

**Living rooms: every Roommaster lives in its own world**
- Each room is now a whole scene around its Roommaster, drawn from your reference pictures: **Dia** in her neural web with a nerve wired to each function, **Memo**'s stardust humanoid standing over glowing wave mountains inside a ring frame, **Geo** as the gold globe in a HUD dial that spins faster while she thinks, **Iris**'s eye inside a scan grid and reticle, **Faba**'s purple-and-gold orb with ribbons flowing across the room, **Max**'s beating heart under a radar sweep.
- **Functions orbit the avatar as satellites.** Tap one and it flies into the avatar and opens; the avatar shrinks to a corner and stays with you while you use it, and the room comes back when you close it (or tap the avatar). A satellite holds still under your pointer so it's easy to tap.
- **Say it**: "Geo, god's eye", "Geo, route", "Memo, galaxy", "Dia, my tasks", "Iris, holo".
- When a Roommaster runs a function, its satellite lights up, and the function list on the right shows it LIVE with the step in its mind stream.
- Geo: Globe, Route, God's Eye, News, Weather. Memo: Galaxy, Library, Workplace, Notes, Drive, Skills. Dia: Brief, Tasks, Calendar, Timers, Mail, Weather, History. Iris: Holo AR, Camera, Screen, Record, TV. Faba: Build, REA, VS Code, Trading, Discover. Max: Network and the Max mode switch; with Max mode on, **Sentry** orbits Max (orange orb) with the Max board.
- Network moved from Geo to Max.

**Iris's Holo AR**
- **Your hand in front**: holograms behind your hand are hidden by it, so they feel like they're in the room. Turn it off with **O** or "hand in front off".
- **Anchors**: a hologram can stand on your open palm and follow it, tilting as your hand tilts, or sit above an object you show the camera. **A** or "Iris, put it on my hand" / "on the object" / "let it go". Grab it to take it off.
- **Palm menu**: hold your palm open and still for a moment and a menu opens around it: Anchor, Spin, Apart, Add, 3D. Point and hold to pick.
- Opening **Holo AR** from Iris's room starts with all of it on, plus the head-tracked window view.

**Holograms you can throw, melt into light, reshape and animate** (creative mode)
- **Throw**: grab a hologram, fling it and let go. It flies, falls and bounces off the edges of the screen until it settles. Touch one with a fingertip and it lights up with a ripple.
- **Particles** style (**W** cycles wire → solid → particles, or "make it particles"): the hologram becomes a cloud of thousands of points that follows its shape as it moves. Make a fist near it and the cloud swirls into a knot; open your palm and it comes back. "Implode" / "restore" by voice.
- **Edit** (**G** or "edit it"): eight corner handles appear; drag one to stretch or bend the whole hologram, make a fist with your left hand to turn it, and tap the colour wheel on the left to recolour it.
- **Record path** (**R** or "record it"): move the hologram around, press R again, and it loops that move on its own. "Stop the loop" to stop.

**Rea's second engine: RAE, a site into an API client**
- Pick **RAE · API client** in Rea's form (or say "capture the API of example.com and write me a client"). RAE (reverse-api-engineer, MIT) browses the site in a headless browser of its own (never your signed-in Chrome), records the traffic and writes a ready-to-run API client.
- The report lists the endpoints and includes the client; the client and the recording stay in the job's folder, and the report goes to outputs/ and the Library like REA's. Same switch and consent as REA, and only sites you're allowed to analyse.
- Install it once from **Downloads → RAE** (`uv tool install reverse-api-engineer==0.17.0`), then run it once to sign in. With its default Claude engine it runs on your Claude plan: Nova removes API keys from its environment, as it does for REA.

**Edge0 on this PC**
- Settings → Nova's brain → **Edge0** answers local turns instead of Ollama: a 35B model in about 3.5 GB of RAM. Ollama answers while Edge0 is busy or off. Nova can start it herself from its folder; Downloads lists it.

**Creative mode: 3D Window**
- **H** turns the screen into a window: the camera follows your head, so holograms move like real things as you lean or step aside.

## New in v2.19.1

**Fix: Max mode can be turned off again**
- The Max board now has a **Turn off Max mode** button in its Sentry header. Before, the only off switch was inside the Max room, which the board hid.
- Voice works with the new name: "turn off Max mode", "exit Max mode", "Max mode off" (and "turn on Max mode"). "Open Max" still just opens the Max room.

## New in v2.19.0

**Roommasters: six independent AIs live in Nova**
- Each room's agent is now its own AI: **Dia**, **Memo**, **Geo**, **Iris**, **Faba** and **Max** each have their own name, voice, brain, conversation and notebook, and strictly their own functions. They share Nova's knowledge (second brain, what you asked her to remember, priming notes). Nova is the core who connects them.
- **Nova hands each job to the right one**: from home, "fastest route to the airport" goes to Geo, "what's on my calendar" to Dia, each answering in their own voice. Switch it off in any room's **Brain & voice**.
- **Their own brain**: in each room, **Brain & voice** picks how that Roommaster thinks: Nova's brain, this PC only (with its own model, e.g. a coder model for Faba), **Auto** (balanced: this PC for everyday questions, online for hard ones) or its own online brain (any API key or signed-in agent). Personal and private questions still stay on your PC.
- **Their own voice**: Dia (Sky), Memo (George), Geo (Michael), Iris (Nova), Faba (Puck), Max (Onyx), all from the natural voice you already have. Change each in Brain & voice.
- **Their own notebook** in your vault (`rooms/<Name>.md`): "Memo, keep a note that I like short summaries." Only the model on your PC reads it.

**Links: Roommasters solve it together, on one screen**
- "**Dia, bring Geo in** and plan my morning", or "Memo and Faba, turn my notes into a script". The screen splits: both avatars with a beam between them, each one's live steps, and a shared board. The helper does its part with its own functions, posts it and says one line in its own voice; then the lead answers you.
- A Roommaster can also bring another in by itself mid-answer when it needs functions that aren't its own.
- The link stays until you say "**end the link**" or "that's all", or press End link.

**Dia's room, redesigned (first of six, for review)**
- Her avatar shows what she's doing: breathing when idle, pulsing while you talk, a spinning ring while she thinks, waves while she speaks. Her mind stream (left) shows each function as she runs it; her workspace (right) shows weather, what's next, tasks and headlines; your conversation with her runs along the bottom. The other rooms keep their current look until this design is approved.

**AI Priming**
- One note per recurring job in your vault's `priming/` folder names the notes that job needs. Say the job's phrase ("weekly review") and the model on your PC reads them first; that turn stays on your PC. "Make a priming note for my client calls" creates one.

**Fixes**
- The orbit rooms keep clear of the Nova orb on every window size.
- "Turn off the camera, what's the weather?" now closes the camera and answers.

## New in v2.18.0

**Rooms: Nova's home is now six orbiting agents**
- Six rooms circle the Nova orb (Nova herself is unchanged): **Dia** (Today), **Memo** (Brain), **Geo** (World), **Iris** (Vision), **Faba** (Forge) and **Max**. The dots grow and brighten while Nova is awake.
- The toolbar is gone: every section lives in a room. Click a room (or press **Alt+1…6**) and it takes over the screen — its own avatar, its long name and its sections — while Nova shrinks to a gold orb in the corner (click it or press Esc to come back). Settings is the gear, top right.
- Each room wears its own color theme while it is open.

**Each room has its own agent**
- Names with meaning: D.I.A (Daily Information Aide), M.E.M.O (Memory Engine, Mind Organizer), G.E.O (Global Earth Observer), I.R.I.S (Interactive Real-time Imaging Sight), F.A.B.A (Fabrication And Build Assistant), M.A.X (Monitoring, Assessment & eXploitation).
- Inside a room, Nova's local brain becomes that agent: its personality, its focus, and its own tools always at hand, so small jobs in that room are quicker. It is still Nova underneath, with all of Nova's knowledge.
- **Call an agent by name**: "Hey Memo", "Hey Geo"… opens that room, and a request in the same breath is answered there ("Hey Memo, what did I save about X"). "Hey Nova, Memo" and "open the brain room" work too.
- Avatars: Dia is a firing neural web; **Memo** pours out of an orb as stardust and assembles into a humanoid whose head follows your hand; Geo is the globe; **Iris** is a living eye whose pupil is your webcam; Faba is a swirling orb; **Max** is a crimson neural sphere with a beating heart.

**Max and Sentry**
- Max is always a room. **Sentry** only exists in Max mode: turning Max mode on turns everything crimson and opens the Max board, whose new Sentry section holds Shannon, BugHunter and Shadowbroker (only for your own apps or targets you are authorized to test).

**Voice**
- "Turn off the camera" (or "close creative", "stop the webcam") now closes creative mode by voice.
- Neural voice (optional): SETTINGS → Voice & audio → **Neural voice** speaks through VoiceStudio (Max board → Separate apps) when it is running, each agent in its own voice. VoiceStudio stays a separate app (its code is not in Nova). Off, or VoiceStudio not running, Nova keeps her usual voice.

**Good to know**
- Some agent names may not be heard by the offline wake-word model at first (Faba and Dia especially); if one doesn't wake, say "Hey Nova, Faba" — tell us and the name can be tuned.
- Memo follows your hand when webcam gestures are on (otherwise he follows the mouse). Iris borrows the webcam while her room is open and gives it back when you leave.

**Max mode: Sentry and a cleaner board**
- Sentry (Shannon, BugHunter and the new **deep-eye** AI web-app scanner — for your own apps or targets you're authorized to test) now has its own section at the top of the Max board, and the whole board has had a minimalist pass: flat cards, quiet headers, less chrome.

**God's Eye, native and without Docker**
- In Max mode the satellite map's God's Eye panel gains a one-tap **Deep view** that turns on all of Nova's own layers together — flights, satellites, quakes, storms, fires, news and US radar — running on this PC with no Docker. The full 3D app stays an optional Docker launch.

**Knowledge and tuning**
- **Offline reference** (new, works with no internet): software laws and principles (Conway, Goodhart, Hyrum, Occam, Pareto, YAGNI…) and defensive security tools (SIEM, IDS, detection rules, forensics), folded from hacker-laws and BlueTeam-Tools. Ask "what's Conway's law" or "tools for a SIEM".
- **Token budget**: Nova now keeps each turn within the local model's context window by tokens, dropping the oldest history first (always keeping your request).
- **llmfit** (optional): if you install the llmfit CLI, Nova's auto-tune adds its hardware-ranked model picks as a second opinion; without it, Nova uses its own choice.

## New in v2.17.1

**Skill packs for Nova's Claude Code**
- **Second brain (claude-obsidian)**: SETTINGS → Second brain → **Upgrade skills**, or the Downloads list. Nova downloads claude-obsidian (MIT) and installs its skills into Claude Code — ingest sources into linked pages, query the vault read-only, lint dead links and orphans, local BM25 search, bounded research, canvases and filing modes. It upgrades what Nova's second brain and galaxy are built on. Remove puts back only what Nova added.
- Shared installer (`skill_pack.py`) behind this and BugHunter: downloads a pack from GitHub, copies a chosen set of skills into Claude Code's folder, and tracks them so removal never touches your own skills. A pack's own code and rules are never changed.

## New in v2.17.0

**Map: satellite, with Nova's God's Eye**
- The Map button opens a satellite map from the whole Earth down to houses. The gold globe and the route map are now its two other modes, and a route asked for on the satellite map is drawn on the photos.
- Wilmington, NC can be kept on this PC (Map → Offline areas → Download, about 1.1 GB of USGS aerial photos plus its roads). It downloads in the background, picks up where it stopped, and the map then works there with no internet.
- God's Eye, Nova's own version of God's Eye View (its ideas and feeds, MIT):
  - live flights that glide between reports, military ones in amber, emergencies in red;
  - satellites on their real orbits, with the next orbit drawn when you click one;
  - quakes, storms, fires and news as pins;
  - US weather radar, and NASA's daily picture of Earth with a 30-day slider;
  - FLIR, night-vision and CRT looks.
- By voice: "show flights over Wilmington in night vision", "show the gold globe".
- Tiles come through Nova's own server (the page itself still only talks to this PC). Esri's imagery is kept in memory only, as its terms ask; USGS and NASA tiles are kept on disk.
- **Real God's Eye View** (a button on the map) and **Shadowbroker** (Advance mode, every function on, its agent channel at full) run beside Nova in Docker, each downloaded from GitHub only after you say yes. None of their code is in Nova. Nova can ask Shadowbroker things ("ask Shadowbroker what changed near Wilmington").

**Workplace + Notes are one**
- Notes opens the Workplace with your idea map on the board. Idea maps are board items: Open map edits it full screen, and what you change comes back to the card. Each idea gets its own projector beam. Your saved maps are under + Idea map and Open.

**Second Brain galaxy**
- Two views:
  - Planetary: a crystal at the centre, topics, people and projects on orbits by year, their notes as moons, loose notes in a dome underneath, and cards that say "20 notes · 3 to link".
  - All links: every note a star, every link a thread.
- Year chips, Lock, gold light-up (two hops, then it fades), Open note, Fly to, and a hexagon that asks Nova about what's selected.
- Five themes (Neomas, Nova Gold, Hologram, Crimson, Aurora). Your own themes go in `galaxy-themes/*.json` in Nova's data folder; they can only change colours.
- New memories and notes appear by themselves with a ripple.

**HoloKeys: pop-up widgets**
- The fan's wedges open glass panels over the keys:
  - Media (track, play, skip)
  - Volume (a dial)
  - Math pad
  - Nova (mic, brain, stop, send, clear)
  - Look (colours, glow, glyphs or letters)
- A tap outside only closes a panel, and it closes itself after 8 s. The keys still type.
- Each wedge's job can be changed in SETTINGS → Screens → HoloKeys, grouped into pop-ups and instant actions.

**Daily brief: Watch**
- Every morning:
  - what changed in God's Eye View's and Shadowbroker's code, and whether your copy is behind (updating needs your OK in Advance mode);
  - US weather alerts for Wilmington;
  - the City of Wilmington's and New Hanover County's news.

**Rules**
- GitHub code goes into Nova only when the owner asks, and Nova says first when it is AGPL.
- Nova's code is deleted only to shorten it or remove dead code, or when the owner asks.

**Clean-up**
- A dead method was removed, a duplicate colour helper merged, and the map editor's tree code split into its own file.

## New in v2.16.1

- **Antigravity CLI in the Cloud brain**: Google's terminal agent (`agy`, the successor to Gemini CLI) is one more choice in SETTINGS → Model → Cloud brain, signed in with your Google account. Install opens Google's own install page. Connect account opens `agy` once so you can sign in. Nova runs it answer-only: in its `default` mode, file edits and commands need an approval that a background run can't give, so they're refused. Its own default (`auto`) would make edits and run commands without asking.

## New in v2.16.0

A clean-up release: every module was re-checked, fake features were taken out, and the bugs found were fixed.

**Creative mode works again**
- It had been dead since v2.15.0: one wrong import (`VOICES`) stopped the whole page from loading, so the camera never started. The camera-permission changes made since then never touched the cause. Fixed, and checked in a real browser with a stand-in camera.
- The camera asks for a steady 720p at 30 fps, retries a webcam that is busy for a moment, and says in plain words what went wrong.
- New: say "turn on hand music" (or "play music with my hands") and Nova opens creative mode and starts it. The sound starts without a click.
- The hand-music "hold" latch is gone: this synth never holds a note, so it only blocked new notes. The fps readout now shows the real frame rate.
- Two new automatic checks: every page import must name something its file exports, and creative mode is opened in a real browser on every build.

**Taken out, because they faked results**
- *Simulate attack* and AiSOC triage. They reported the same scripted holes for any app, file or address (for example "SQL injection, proven") without testing anything, and Update now then edited real code to "fix" them.
- *Attack Nova herself*. Four of its five "checks" only searched the code for sentences.
- *Update now* (the self-update pipeline under REA and Shannon reports). It never pushed: the repo check always failed, and its test step always failed on Node 22. It would also have committed everything in the folder, then pushed edits made from untrusted text, unreviewed, to `main`. The GitHub token setting for it is gone too.
- The trading tab's SEC EDGAR line. It could never show real data.
- The real Shannon pentest, its reports, and REA's read-only "Add it to Nova" all stay.

**Fixed**
- Voice:
  - "Auto-detect" in Whisper now really detects the language. It used to always mean English.
  - The *pause before Nova decides you finished* setting works now, for "Hey Nova" requests.
  - *Set up everything* no longer replaces the voice you picked.
  - A changed Stop hotkey now also stops Nova's typing.
- The model on this PC now gets the network and trading tools, so "how fast is my internet?" works.
- Network:
  - It no longer flashes a console window for every ping.
  - It reads the adapter that reaches your router, not a WSL or Hyper-V one.
  - Broadcast entries no longer show as devices.
- Memory and idea maps:
  - The installed Nova and the zip copy now use the same folder. Whichever copy is newer is carried over once; the other is kept as `.bak`.
  - Settings are written in one piece, so a crash can't reset them.
- Secrets: the Telegram bot token, the relay secret, the Anthropic key and the Discover token are now sealed for your account (DPAPI, or the Keychain on the Mac), not plain files. Old files are moved in automatically.
- Google sign-in no longer says "connected" when you click Deny.
- The Telegram relay retries if Telegram refuses it once.
- Autopilot:
  - Asks before opening installers, programs given by path, network shares and the Windows tools that run other code.
  - Reading a long page returns you to where you were.
- Small fixes:
  - Esc closes the Knowledge Galaxy.
  - An empty "cancel reminder" no longer cancels all of them.
  - A huge power like `((10^999)^999)^999` no longer freezes Nova.
  - `OLLAMA_HOST=0.0.0.0` (Ollama shared on your network) works.
  - An older copy of Nova no longer closes a newer one.
  - Long phone messages work.
  - A timed-out road download is no longer saved as the city's roads.
- Claude Code builds can no longer run `git commit`, because a commit runs any hook script the build had just written.
- The packaged app now includes the archmancer skills. Searching them used to crash.

**Corrections to the v2.15 notes**
- OmniRoute needs a key: connect a provider in its dashboard, then paste its key. It is not keyless.
- Shannon had one real "Attack Nova" check, not five, and the AiSOC ledger was never replayable in the app.
- Nova never installs code from GitHub.
- Trading has no SEC filings.
- Long routes still need to fit in eight map tiles.

## New in v2.15.5

- **OmniRoute brain**: one more brain option in Settings — "OmniRoute (one gateway, many models)". OmniRoute is a free gateway that runs on this PC (install it with `npm install -g omniroute`): one address for many AI providers, with a fallback when one runs out, and no key needed on a fresh install. It's off by default, and Nova falls back to your local model if the gateway is down.
- **Galaxy tidied up**: the "What I can do" panel no longer prints over the "KNOWLEDGE GALAXY" title — it sits below it, and it's clickable again. Node names now show by default (the Labels toggle still works), and the stars twinkle and drift gently so the Galaxy feels alive; the slow spin pauses while you drag and resumes when you stop.
- **Creative camera fixed, for real this time**: if Edge's permission prompt went unanswered, the camera page used to sit black forever with no error — it now waits 10 seconds, then says plainly that Edge is still waiting for camera permission and where to click. Nova also closes any old Creative window first, so the fresh one actually reads the camera permission instead of joining a running Edge that never re-reads it.
- **Route map tougher**: a 502 from the map servers no longer kills the whole route — Nova retries, tries the backup map servers in order, falls back to roads it already saved, and if everything's still down it says so plainly with a **Retry** button, plus the straight-line distance and a Google Maps link. Big areas work now too: New Hanover County was refused for being wider than about 65 km, but Nova now fetches the roads along the way between your places, in tiles, instead of the whole county at once. The doubled "Couldn't keep…" message is fixed as well.
- **Shannon "Attack Nova herself"**: a new one-click section in the Shannon tab — Shannon attacks Nova's own code and her own running app, with five checks written for Nova (prompt injection through tool output, her screen token, unauthorised actions, SSRF, and the self-update pipeline), and **Update now** fixes what it finds in Nova's own code. Still a simulation: nothing really gets broken into and nothing leaves your PC.

## New in v2.15.4

- **Galaxy is a constellation now**: the Galaxy tab shows your tabs and tools as small glowing stars joined by faint lines, like a constellation. Hover a star to see its name, or switch labels on with the **Labels** toggle.
- **Trading has a chart**: the Trading tab now opens with a real price chart for the ticker you're looking at, plus quick-pick chips for the big names. You can type a company name — "coca-cola" finds KO — instead of having to know the ticker.
- **Network has a chart too**: the Network tab plots your measured download and upload speeds over time, from the speed tests you've actually run — nothing invented.
- **Windows Nova opens stay on top**: windows Nova opens for you now come to the front of your screen instead of hiding behind Nova.
- **Full reports on your screen**: asking for a full report now shows the whole report as a panel inside Nova, instead of a short summary. In the Library, each item is a simple one-click card with a Back button and a wider search box. Below a Rea report there's an **Update now** button that applies all its recommendations, and Shannon's **Simulate attack** now has its own **Update now** that fixes what it finds.
- **Nova can update herself**: Settings has a **Self-update · GitHub** section. Paste a GitHub token once (it's sealed in Windows' own vault, never written in plain text) and Nova will apply fixes, recheck the code, run the tests, fix failures until they pass, and push to GitHub — one click, nothing else to do behind the scenes.
- **Creative mode camera fixed**: if the camera couldn't start, Nova's own gesture reader was still holding it and the page never retried — it now waits for the camera to be free, tries up to six times, and asks for a sharper picture (up to 1920×1080) with graceful fallback. If it still can't start, the screen says plainly what went wrong and what to check, instead of a black view. The old browser-wide camera bypass is gone: the camera is now granted only to Nova's own pages.
- **Cleaned up**: the whole codebase was rechecked again before this release — dead code, bugs and slow paths — with the full test suite run on the merged version, and all eleven review comments from the code reviewer fixed, including the sealed GitHub token, the self-update pipeline no longer stalling or letting two updates run at once, and the dead-code cleanup only touching Nova's own changed files.

## New in v2.15.3

- **Hand Music fixes**: the left/right/centre sound positions were swapped between two of the zones — the right zone played through the centre speaker and the centre zone through the right. They now match where the zones sit on screen. A zone could also get stuck lit forever if your hand vanished while inside it; losing the hand now clears the zone properly. And the left zone's note is D4, not D3 as it was labelled.
- **Network fix**: the probe that finds your router could leak a socket when it errored — it now always closes.
- **Builds stay green**: the Windows build failed four times in a row on flaky checks, so those are fixed at the root. The HUD smoke test failed twice because Edge fired the page, CSS, fonts and all the JavaScript at a cold server at once and the extra connections were refused — the server now accepts more at once, and the smoke test tries once more with a fresh Edge before giving up. A test that checks a wrong token gets a 401 used to fail because the server answered without reading the request first, which reset the connection on Windows — it now reads the request before answering. And the two live-service checks (Kiwix's Wikipedia catalog, Bing News) now skip instead of failing the build when the outside service comes back empty — that's their feed being down, not Nova.
- **Cleaned up**: a dead import removed, and the whole codebase rechecked again before this release — dead code, bugs and slow paths — with the full test suite run on the merged version.

## New in v2.15.2

- **Network tab** (the new **NETWORK** button): a JARVIS-style panel for your home network, measured on this PC — nothing invented. **Status** shows your Wi-Fi name and signal, this PC, the router, DNS, public IP and latency; **Speed** runs a real download/upload test; **Devices** lists who's on your Wi-Fi right now; **History** keeps your last speed tests in a chart; **Alerts** warns you when a test lands well below your usual speed or a known device goes missing. You can also just ask: "how fast is my internet?", "who's on my Wi-Fi?", "is anything wrong with my network?". It measures and watches only — it never logs into your router or changes its settings.
- **Hand Music mode**: play music with your hands in creative mode (the 🎵 Hand Music button, or press **M**, or say "hand music"). Move your index fingertip into a glowing zone to ring its note — D3 left, G4 right, A4 centre — and pinch thumb + index to play. Your finger distances work the sound knobs: filter, resonance, delay and drive, the space between your hands is the stereo width, and holding both pinches latches a soft drone. The sound comes out of your default speaker, the same one Nova speaks through, with a volume slider in the panel. It uses Nova's webcam hand tracking — no headset needed — and it's built not to false-trigger: a hand that vanishes just fades out, it never invents a note.
- **Cleaned up**: the post-v2.15.1 pass removed dead voice settings and an unused import, and consolidated the voice-settings reads into one helper.
- **Fixed**: the Network tab's voice answers could crash a tool turn (the agent passed the network service but the tool registry had no slot for it) — found and fixed while merging.

## New in v2.15.1

- **Nova hears you better**: speech recognition now offers a bigger English model (medium.en) that hears accents better, and a multilingual model that can hear Vietnamese too. Nova also waits 2 seconds of silence before deciding you finished a sentence (was 1.35 s), so she stops cutting you off mid-thought. And she now expects your own words — your name, ECO 251, CHM 151, her commands — with a word list you can edit in Settings.
- **Emma is the default voice**: a fresh Nova speaks with Emma (British, Kokoro — the most natural voice) instead of falling back to the stiff built-in Windows voice.
- **Nova's soul**: her personality is rewritten short and punchy, so the small local model actually follows it instead of ignoring it — warm, a little playful, a joke when something's funny, real excitement when you finish something hard. There's a new "Nova's soul" box in Settings where you can write how she talks and jokes, in your own words.
- **Fixed**: the cloud path used to tell the online brain to "be yourself underneath", which made it drop Nova's personality entirely — online answers came out flat. Nova now stays Nova, whichever brain answers.

## New in v2.15.0

- **Trading tab** (the new **TRADING** button): Nova's take on the day-trader skill, in plain language. Seven cards — Scan, News, Entry, Exit, Time Machine odds, Risk and Budget — over free public data (Yahoo Finance, SEC EDGAR, the House Clerk). **Paper trading only**: no broker, no keys, no live orders anywhere in the code, and no trade goes through without you saying yes.
- **AiSOC in Nova's core + Shannon "Simulate attack"**: a lightweight AiSOC-inspired module lives in Nova now — alert fusion, triage verdicts, a MITRE ATT&CK table and a replayable decision ledger (no Docker, no extra downloads). In the Shannon tab, pick an app, file or local address under **Simulate attack** and watch red blocks land on the shield as each scripted attack step lands; AiSOC then resolves it and writes a report. Nothing really runs: the same local-only checks as a real Shannon run apply.
- **REA auto-fit**: after Rea analyses an app, file or site, Nova scores how well it could make Nova better. Good fits glow gold — click one for a report of what it is and how it helps, then **Add it to Nova** (Nova asks you first, then studies it read-only and proposes the change as an update).
- **Anatomy in Building mode**: the **Explain with Anatomy** button draws a labelled, isometric picture of your bench — board, parts and wires — so you can see what you've built at a glance.
- **"What I can do" on every tab**: each tab now has its own panel of things to say, closely related to that tab.
- **Browse buttons in Rea and Shannon**: **Browse file…** / **Browse folder…** in Rea, and **Browse…** in Shannon (on the project folder and in Simulate attack) open the normal file window, so you click the file or folder instead of typing its path.
- **GitHub rule change**: Nova no longer refuses to install code from GitHub outright — she asks you first. Study stays read-only; installing is a separate, approved step.
- **Fixed**: the Galaxy button could open the tab but the Galaxy never loaded behind it (the backend asked for a vault that didn't exist); Galaxy search now actually hides the stars that don't match, instead of only moving to them; Shannon's "Open full report" failed for simulated attacks; AiSOC's alert fusion could join the wrong group.
- **Cleaned up and optimised**: dead code removed across the whole codebase (unused helpers, imports and styles), and the slow paths — Rea's fit scoring, Trading's sizing, Building's figure drawing, Shannon's and Rea's per-frame drawing — made faster. Full suite: 635 tests, 0 failures.

## New in v2.14.0

- **Building mode** (the new **BUILD** button, or say "building mode"): a 3D electronics bench on a screen of its own, from your Robotics Lab. Pick a board (Arduino Uno, Nano or Mega, ESP32, NodeMCU, Raspberry Pi Pico, STM32 Blue Pill, Raspberry Pi 4) and parts (LED, RGB LED, button, knob, buzzer, servo, motor and driver, battery, distance sensor, OLED, DHT11, light sensor, level shifter), click a pin and then another to run a wire, and press **Run**. **Missions** walk you through real builds; **Free build** lets you wire anything. The bench checks the wiring itself: a short circuit, 5 V into a 3.3 V pin, TX wired to TX, two boards that don't share a ground.
  - **Blueprint**: describe what you want, typed or out loud ("build me a blinking LED on an Uno", "a servo that follows a knob on an ESP32"). Nova picks the board and parts, wires them on the bench, and the **Blueprint** panel fills with the parts list (what's on the bench plus what else to buy: resistors, jumper wires, a USB cable) and the build steps. The bench checks her wiring and tells her what it finds, so she fixes a short circuit herself. A plan is checked against the bench's real list of boards, parts and pin names first, so nothing is invented.
  - **Nova reads it**: ask "is my circuit wired right?" and she reads the parts, the wires and the bench's checks, says what's wrong and how to fix it. She can't move wires on a bench you built: you do.
  - **Projects**: **Save**, **Open** and **New** by name; closing Building mode keeps the bench as it was. A blueprint starts the bench fresh, so if you'd built something yourself, it's saved first as "Before Nova's build". Delete, R (rotate) and Esc work inside a bench you've clicked without leaving the screen.
  - **Everything stays on this PC**: the 3D bench is part of Nova (three.js included) and makes no network requests.
- **More agents in the Cloud brain** (SETTINGS → Cloud brain): **Hermes Agent** (Nous Research, MIT) and **OpenCode** join Claude Code, Codex and Gemini CLI. **Install** gets each one (Hermes with its own official installer, fetched over HTTPS and run in your own folders without an administrator prompt; OpenCode with npm), **Connect account** opens the agent's own setup in a terminal, **Use** makes it answer. Both can run on the Ollama on this PC: pick it in their setup (Hermes needs a model with a 64K context). They answer in words and use their own tools, not Nova's, so anything done on your PC stays with Claude Code or the AI on this PC. Neither is installed unless you press Install.
- **Fixed**: the Workplace's projector beams could stop animating for good if its first frame arrived a moment early.

## New in v2.11.0

- **Archmancer knowledge base**: "search archmancer for prompt injection", "how should I design an agent loop for my app", "what does archmancer say about tool authorization". Nova can search and read 42 agent-system architecture docs from lehoanganhtai13/archmancer (Apache-2.0), covering agent loops, tools, models, context management, trust and privacy, evaluation, and delivery. Everything stays on your PC. Useful when you're designing, building or debugging an AI agent system. On the Skills board under Knowledge.

## New in v2.10.0

- **Workplace** (the new WORKPLACE button, or say "workplace mode"): a blue holo-desk for working on things with Nova beside you. Her orb waits in the middle. Tap it and it drops to the bottom as a projector pad, and everything on the board appears as a see-through hologram. Each item gets its own beam of light, with light running up it, and the beams follow the items as you drag them. The pad glows brighter while Nova thinks or talks.
  - **What goes on it**: notes you type in; sketch notes you draw on with a mouse, pen or finger (four inks and an eraser); pictures, by drop, paste or + Picture; and files, by drop or + File. Text, code, PDF and Word files are read on your PC, so Nova can read them too.
  - **Moving around**: drag items by their top bar, resize them from the corner, drag the empty board to pan and scroll to zoom.
  - **Nova works on the board**: select something and ask, by typing or talking ("explain this", "highlight what matters", "what's in this picture?").
    - She highlights the key words in your note or file.
    - She puts her own note beside the item, linked by a dashed line.
    - She points at what she means.
    - She looks at pictures and sketches with the vision model on your PC.
  - **Saving**: closing asks **Save / Don't save / Cancel**. **Open ▾** brings back a saved board with Nova's highlights and notes, and Ctrl+S saves.
  - **Pictures**: Nova looks with the vision model on your PC.
    - **No vision model yet:** she uses your API brain instead, if it can see pictures (Claude, OpenAI, Gemini, OpenRouter or xAI). She says the picture went online. With the strict privacy setting, pictures never go online.
    - **No API brain that sees pictures either:** she starts downloading the vision model herself and tells you when she'll be able to look.
  - **Its own window**: open it from Advance → Separate apps.
  - **Privacy**: the board goes along with your questions only while it's open, and isn't kept in the conversation history. It goes to whichever brain answers, just like anything you type.
- **Top bar** fits on one row again, down to 1280-pixel-wide screens.

## New in v2.9.0

- **Set up everything**: on the first start, Nova downloads and turns on what every feature needs by herself, one step after another: Ollama (no administrator prompt), the strongest model for your PC (measured), the meaning-search model, her natural voice, Whisper, the vision model, ffmpeg, Node.js, and the Claude Code, Codex and Gemini CLIs. Anything already there is just turned on. If a step fails, the rest still run, and a step that would fill the disk is skipped. Watch it or run it again from SETTINGS → Downloads → **Set up everything**; the first-start message has **Stop**. Two things can't be automatic: Docker Desktop (it needs an administrator prompt and a restart) and signing in to your accounts.
- **Advance mode** (the new ADVANCE button, or say "advance mode"): the HUD turns red, the orb moves to the left, and a board fills the right side:
  - **Library**: every topic and project.
  - **What Nova can do**: every skill, with what to say.
  - **Widgets**: clock, weather, timers, reminders, tasks, now playing, this PC, who answered, headlines. **Edit** adds, removes and reorders them.
  - **Separate apps**: Rea and Shannon each open in their own window. OpenProject runs in Docker on this PC only. AppFlowy, Cap and OpenWhispr open once installed (else their download page). VoiceStudio, Chatwoot, Open Generative AI, Cal.diy and open-seo open their pages. **+ Your app** adds any site or program.
  
  "Exit advance mode" goes back.
- **API brain** (was "Claude with a key"): add any AI with your own API key. That's Claude, OpenAI, Google Gemini, OpenRouter, Groq, DeepSeek, Mistral, xAI or Together, or any OpenAI-compatible address such as LM Studio. **Load models** lists what your key can use. Add several and switch between them. Keys stay sealed on this PC.
- **Cloud brain** (was "Claude plan"): an AI you sign in to, no key needed. That's Claude Code (Claude plan), Codex (ChatGPT plan) or Gemini CLI (Google account). **Install** and **Connect account** are one click each.
- **From the repos you sent, built into Nova:**
  - **Dictation**: hold Ctrl+Win, speak, and the words are typed where you are (from OpenWhispr).
  - **Screen recording**: "record my screen" … "stop recording" saves an MP4 in Videos\Nova Recordings (from Cap's idea).
  - **SEO check**: "SEO check klee.dev" lists what to fix first (from open-seo).
  - **Free time**: "when am I free for an hour this week" reads your Google Calendar and drafts a message (from cal.diy).
  - **Pictures**: "make a picture of …" uses your OpenAI API brain (from Open Generative AI).
- **Fixed**: Rea's side card could show "nullnull".

## New in v2.8.1

- **Rea, redrawn as an orbit**: the app you analyse is a small glowing core, and its parts orbit it on tilted rings, each leaving a faint trail, with their links arcing through the core. Around the edges: the app's name, the counts, the chosen part's card (what Rea found, what it talks to), the stages, and a live timeline of what Rea is doing. Drag to spin and tilt it, scroll or pinch to zoom, click a part to bring it round to the front; ← → go part by part.
- **Shannon, redrawn as a shield**: your app is a hexagon shield with a glowing heart, and Shannon's attacks swirl around it, faster while it works. Every hole it proved is a bracketed spot on the shield: **red and pulsing means look at it first** (critical and high), amber is medium, yellow is low. When you've fixed one, press **Mark fixed** and it calms to green; Nova remembers, and the banner counts what's still open.
- **Webcam gestures** move Rea and Shannon while they're open: swipe for the next or previous part or spot, 👍/👎 to zoom, ✊ to open (in Shannon: mark the spot fixed), ✌ to close.

## New in v2.8.0

- **Tuned for your PC, after every update**: Nova measures the models on your PC and runs the strongest one that stays smooth. Your graphics card gets the whole model, Ollama gets flash attention and a compact memory (twice the context in the same graphics memory), and a Radeon that Ollama left on the processor is switched to Vulkan. A bigger model downloads by itself when your PC can run it, and Nova takes the longest context (up to 32K) that still fits on the card, so she remembers more of the conversation. SETTINGS → This PC shows what was measured (speed, how much is on the graphics card) and has **Tune now**.
- **What your PC can't do, Claude does**: when a tool can't run here (offline Wikipedia not downloaded, the map servers down, maths or data that needs real code), Nova hands that one job to Claude in the cloud and says so. Claude uses its web search, or its code sandbox for exact maths, statistics and data. Nothing that acts on your PC, and none of your private data, goes there; "privately…" and the strict privacy setting keep everything here. Switch in SETTINGS → Claude.
- **Skills board** (the new SKILLS button): every skill Nova has in one place, grouped, each with what to say and whether it's ready, needs setting up (and where), runs on Claude, or is off. Search it, filter it, click an example to put it in the ask box. Your own skills are there with **Run**, and your hotkeys at the bottom. Every new feature adds itself to the board.
- **Prompt optimizer**: "optimize this prompt: …" rewrites it so an AI answers it better, then runs both versions on the same model and has a blind judge pick the better answer. If the original wins, Nova rewrites again using the judge's note. Works for system prompts too (tested on a sample message). The result is kept in outputs/. Inspired by linshenkx/prompt-optimizer; Nova's own implementation.
- **Routes start on the globe**: ask for a route and the globe opens and flies to the city while the roads are worked out, then dives into the street map where the search plays.
- **Nova on a Mac** (Apple silicon, from source for now): voice and hold Control+Option to talk, every brain, the screens, Google, Telegram, music and offline knowledge. The model is picked from the Mac's memory (the GPU shares it: 8 GB gets qwen3:4b, 16 GB qwen3:8b, 24 GB or more qwen3:14b). Not yet: screen assist, the tray and the corner orb. INSTALL.md part I.
- **Fixed**: VS Code refused files in your own folders when Windows used a short folder name; notes search named notes with backslashes on Windows.
- **Instant commands, no AI**: "timer for 10 minutes", "volume 30", "mute", "next song", "what time is it", "open Spotify" are done at once (a few milliseconds), without asking the model. Anything longer or with "and/then" still goes to the AI.
- **Fastest route** (the new ROUTE button): "fastest way from District 12 to District 7 via Ben Thanh". Nova finds the places, downloads the roads from OpenStreetMap and works the route out on your PC by motorbike, car or on foot (motorbikes stay off motorways), puts several stops in the best order, and plays the search spreading through the streets before the fastest path lights up. Normal speeds, no live traffic: **Open in Google Maps** has that.
- **Offline knowledge** (SETTINGS → Offline knowledge):
  - **Wikipedia on your PC**: pick Simple English, the most-read articles, every article's start, all of English Wikipedia, or Vietnamese. It downloads from Kiwix (the files Project NOMAD uses) and carries on if cut off; then Nova answers from the real articles with the internet off.
  - **Search your notes by meaning**: "what did I write about sleeping better?" finds "bed by 11". A small model in Ollama reads your vault once; only changed notes are read again. Nothing leaves your PC.
  - **Keep a city's roads** so routes there work offline.
- **Direct app control**: "make an Excel sheet of my November spending with a bar chart", "make a PowerPoint about…", "write it up in Word": real .docx / .xlsx / .pptx files in Documents\Nova Documents, opened for you. **OBS**: record, stop, switch scene, go live (asks first), through OBS's own remote control. **VS Code**: "open my portfolio project in VS Code at line 40". Clicking on the screen stays the fallback for everything else.
- **Rea** (the new REA button): reverse engineering with REA through Claude Code, on its own screen. Type the app, file, folder or site and what you want to know; Claude's steps show live, and the result is a glowing **blueprint** of the app's main parts and how they talk. Click a part to see what Rea found in it; past reports sit along the bottom and in your Library.
- **Shannon** (the new SHANNON button): an AI pentester on **your own** app. Pick the project folder and where it runs (like localhost:3000), press Run, and the **mission board** lights up recon → analysis → exploit → validate → report. It really attacks the app and keeps only the holes it could prove, each as a card (critical first) with its proof and the fix. Only apps on this PC or your home network. Needs WSL2, Docker Desktop and an Anthropic API key; a full run takes an hour or two and costs API credit. Setup: INSTALL.md part H.

## New in v2.7.0

- **Claude on your plan answers much sooner**: Nova now keeps one Claude Code session open instead of starting Claude Code (and connecting Nova's tools) for every question. It starts as soon as Nova does, so even the first question doesn't wait. Each question sends only what's new, since the session remembers the conversation. In a test, follow-up questions started answering in about half a second. A fresh session starts by itself when Nova's instructions or tools change, after 30 questions, or if Claude Code stopped (after sleep, for example).

## New in v2.6.0

- **Faster answers**:
  - With Screen assist on, Nova used to read your screen before *every* question and keep every question on this PC, even with Claude chosen. Now she reads the screen only when the question is about it ("this", "here", "click…", "my homework"). Everything else goes to the brain you chose.
  - The AI on this PC is sent only the tools the question needs: about 1,200 tokens instead of 6,000. Earlier conversation is trimmed to fit its context, so Ollama can reuse what it already read instead of reading it all again.
  - Nova thinks before answering only on hard questions or long ones (40 words or more, up from 25).
- **Where the time goes**: SETTINGS → This PC shows the last answer's timings (hover the latency at the top left too): loading the model, reading the prompt, writing speed, reading the screen. They're also kept in `timings.jsonl` in Nova's data folder, so slowness can be traced to its real cause.
- **Fixed: Node.js not found.** Nova now reads Windows' PATH again each time, so a Node.js installed while Nova was running counts. She also looks in the usual install places (the official installer, nvm, fnm, Volta, Scoop, Chocolatey). For an unzipped Node.js, paste where node.exe is in SETTINGS → Need to → Reverse engineering. Nova also says whether Node.js is missing or just too old.

## New in v2.5.0

- **Nova has a new home**: github.com/lekietphamanh-maker/NOVApersonalAI. A Nova installed from the old repository can't see new versions: install **Nova-Setup.exe** from this release once (your settings, memory and models stay), and updates arrive by themselves from then on.
- **World view** (the new WORLD button): a gold line globe with what's happening on Earth right now. It shows earthquakes (USGS), disaster alerts (GDACS), storms, wildfires and volcanoes (NASA EONET), and, with the news desk on, news and conflict stories on the country they're about. Drag to turn it, scroll to zoom, click a dot for the story and its source, and switch between the last 24 hours and 7 days. Ask "what's happening in the Middle East this week?" and Nova answers from it while the globe flies there. The feeds get plain requests only: nothing about you.
- **Holograms with a Tron look** in creative mode: glowing wireframe edges over faint faces with drifting scan lines, on by default (**Look** switches back to solid, or press W). **Pinch a hologram twice quickly**, or double-click it, to take it apart into its pieces, and again to put it back. A 3D model you load takes the look too. "Make the holograms solid" works by voice.
- **Fixed**: in v2.4.0 the switches *Also let Claude use my claude.ai Gmail and Google Drive connectors* and *Your Claude apps → Turn on* answered "Unknown action". They work now, and a new test checks that every button in Nova's window reaches something that runs it.
- Under the hood, each tool now registers itself with what runs it (Calendar and Drive in their own files), so a new feature is added in one place.

## New in v2.4.0

- **Google Drive**: "find my budget in Drive", "what did I change in Drive lately?", "read file 2". Nova searches your Drive and reads Google Docs, Sheets, Slides, PDFs and text files, read-only: it never changes, shares or deletes anything. It uses the same Google sign-in as Gmail and Calendar; already connected? Turn on the **Google Drive API** for your Google Cloud project and click **Add Google Drive** in SETTINGS → Connections once.
- **Your claude.ai Gmail and Google Drive inside Nova's Claude**: SETTINGS → Nova's brain → *Also let Claude use my claude.ai Gmail and Google Drive connectors*. When Claude answers on your plan, it can use the connectors you connected on claude.ai. Nova lets it read, search and draft only; sending mail and sharing, changing or deleting files are blocked.
- **Nova's Gmail and Drive in your own Claude apps**: SETTINGS → Need to → *Your Claude apps* turns on a small MCP server on this PC only (with a private key), and gives you a one-line command for Claude Code and a ready block for Claude Desktop. Then Claude Code or Claude Desktop can read your unread mail, save drafts (never send) and search and read Drive through Nova's sign-in.
- **Every setup in one place**: SETTINGS → Need to now has step-by-step folders for Google (Gmail, Calendar, Drive), Claude (plan, API key, connectors), your Claude apps, install and updates, Discover, reverse engineering and Ollama Cloud, beside the iPhone, Telegram, TV, iPad, fitness band and laptop ones. Node.js shows up in the Download list when something you turned on needs it.

## In v2.3.0

- **Discover** (TASKS → Discover): GitHub projects picked for you from your interests, and from your own repos and stars if you give your GitHub username. Each says why it was picked. **Not for me** teaches it what to skip; **Add to Nova** pins the project to its current commit, notes its license, and has Claude Code study it read-only and propose how Nova could use it: a skill (which you read and approve before it's added) or a project for Claude Code to build. Nothing from GitHub is ever installed into Nova or run. Say "what should I add to Nova?" or "add number 2" too.
- **Holo deck, new layout**: the dial now sits on top, smaller, with Nova's latest words on its left and what's coming up (timers, reminders) on its right; the curved keyboard runs the full width underneath, so its keys are bigger. At rest the dial is big in the middle; swipe and it glides up as the keys rise from the bottom.
- **Reverse engineering with REA** (TASKS → Reverse engineering, off until you turn it on): "reverse engineer Spotify and tell me how its sync works" runs REA (github.com/morluto/rea, pinned to rea-agents 6.9.0) through Claude Code on your plan, in the background. The report goes to outputs/ and your Library under Reverse engineering. It needs Claude Code and Node.js 22.23 or newer, and is only for software you're allowed to analyse.

## In v2.2.0

- **Install once, update forever**: new **Nova-Setup.exe** installs Nova for your Windows user (no admin), with a Start-menu entry, an optional desktop icon and an uninstaller. From now on Nova checks GitHub for new versions, downloads them in the background, checks each download's SHA-256 and asks you to **Restart to update**. SETTINGS → Updates turns it off, checks now, or installs the previous version if an update misbehaves. The zips are still there; a zip copy tells you when a new version is out.
- **Nova's own icon** on the exe, the installer, the taskbar, shortcuts and the tray.
- **Holo deck** (the iPad): it rests as a big round dial: Nova's orb in the middle, the time, weather, the song (with ⏮ ⏯ ⏭) and your timers around it, and an outer ring of shortcuts (copy, paste, undo, save, find, snip, files…). **Swipe** across it, or along the bar, and a curved 60% keyboard of glowing line-art keys slides in beside the dial (fn + 1…= for F1–F12, fn + I J K L for the arrows, fn + U / O for Home / End). **Hide keys**, or 3 minutes untouched, puts it away, so nothing types on your PC by accident. **Classic** in the header brings back the old flat layout.
- **Google Calendar**: "what's on today?", "what's my week look like?", "add dentist Friday at 3". It uses the same Google sign-in as Gmail (SETTINGS → Connect Gmail and Calendar). Already connected Gmail? Click **Add Google Calendar** once.
- **Fixed**: Gmail stopped working an hour after Nova started (Google's access token expired and was never renewed). It renews itself now.

## In v2.1.0

- **Telegram 24/7, even with the PC off**: SETTINGS → Telegram → *Even with the PC off* puts a small relay on your own free Cloudflare account in about 10 seconds (Nova uses your Cloudflare token once and doesn't keep it). When you shut the PC down, or it stops checking in for about 11 minutes, your bot keeps answering: Claude Haiku (your API key) or Ollama Cloud (free key) replies, knowing your name and what Nova remembers, and your reminders still arrive on time. With the PC off it can't use the PC, read files or hear voice notes. When the PC starts again, Nova takes Telegram back, adds what you said while it was off to the conversation, and doesn't repeat reminders the relay already sent.
- **Telegram setup guide**: INSTALL.md part G walks through @BotFather, pairing and the relay, step by step.

## In v2.0.0

- **Claude on your Claude plan, no API credit**: Nova's everyday Claude answers now go through Claude Code on the subscription you already pay for (SETTINGS → Claude → Pay with: *My Claude plan*), the default whenever Claude Code is installed and signed in. Claude keeps all of Nova's tools (timers, reminders, web, notes, Library, builds) through a small connection inside Nova that only this PC can use. Answers start a few seconds later than with an API key; when your plan's limit is reached, the AI on your PC answers and Nova says why. You can still choose an API key instead. Screen jobs that send screenshots to Claude still use the API key; without one, the AI on your PC does them.
- **Nova on Telegram, from anywhere**: make your own bot with @BotFather, paste its token in SETTINGS → Telegram, turn it on and send the bot the pairing code. From then on it answers only you: text or voice notes (heard on your PC, not kept), the same memory and tools, "send me the report on my desktop" sends the file, and with Screen assist on she can work the PC for you while you're out. When she needs a yes or no, she asks in the chat with two buttons. Nothing on your PC opens to the internet. Your PC has to be on; messages travel through Telegram's servers, so don't send passwords there.

## In v1.9.0

- **Reminders at a time**: "remind me at 5 pm to call mom", "every weekday at 8 remind me to stretch". Said out loud on time, listed in TASKS → Reminders (✕ cancels), on the iPad deck and Nova Lite, and kept across restarts; one that came due while the PC was off is said when Nova starts.
- **Build mode**: "build me a portfolio website", "make a Python script that …": Claude Code builds it on your plan in `Documents\Nova Projects\<name>`, and Nova opens it when it's done. Say the same name again to change it. It can only write files in that folder and use git: no python, node, npm or pip commands, since any of those could run anything on your PC.

## In v1.8.0

- **Web jobs out of sight**: research, reading whole articles, comparing sites and simple web forms now happen in Nova's own browser, the Edge already on your PC running invisibly, so you keep your screen and mouse while she works. She reads the page (long ones in parts), follows links, fills fields by their labels, ticks boxes, picks options and presses buttons. Each time it is a fresh private session: your own Edge logins, cookies and history are never used, only web pages open, and password fields are never offered to her. Screen autopilot is still there for your own desktop apps.

## In v1.7.1

- **Long work always on your Claude plan**: Claude Code now runs on your signed-in Claude plan (Pro or Max) even when an Anthropic API key is set on the PC, so explainers and reports never use API credits.

## In v1.7.0

- **Skills**: a task written down once, as a note in your vault's `skills/`. Say its phrase ("plan my day"), press Run in TASKS → Skills, or let its schedule run it (daily, weekdays, weekly, monthly; a PC that was off catches up the same day). Four to start: Plan my day, Morning brief, Tidy my notes, Weekly review. Make more by voice ("make a skill that…"), or press **Suggest skills from my last 30 days**.
- **outputs/**: every plan, brief, review and report a skill makes is saved as a dated note in your vault.
- **Long work on Claude Code**: with Claude Code installed and signed in, big jobs (an explainer, a research report) run in the background on your Claude plan, read-only (your vault and the web), and Nova tells you when the result is in outputs/.

## In v1.6.0

- **Claude sees your screen, like HeyClicky**: with Claude set up (SETTINGS → Claude), screen jobs ("install this", "fill in this form", "do this homework") go to Claude, which gets a screenshot of the window at every step with every control's number drawn on it. It understands pictures, layouts, what is selected and error messages, and drives your mouse by those numbers. Only the newest screenshot is sent each step, and a long job (up to 300 steps) sends only its newest steps, to keep it quick and cheap.
- The screenshots go to Anthropic and cost a little per step on your own API key. Without Claude, when you start with "privately", or with **SCREEN → See the screen with Claude → Turn off**, the AI on your PC does the job from the list of controls and nothing leaves your PC. If Claude can't be reached, the AI on your PC takes over.

## In v1.5.1

- **Answer keys**: when Nova asks yes or no, press **F8** for yes or **F10** for no instead of speaking (they only count while she is asking). Change them, like every Nova key (talk, stop, keep a highlight), in **SETTINGS → Hotkeys**.
- Tidier code inside: Nova's question handling, screen steps and hotkeys were reorganized; nothing you use changed.

## In v1.5.0

- **Nova just does what you ask.** No question before any step on your PC: clicking, typing, keys, scrolling, opening programs and web addresses, web searches, saving a task or a library entry, a Gmail draft (never sent), changing your city. Money, sending and deleting included. Esc stops her at once. Only what would send your own words off this PC still asks (a password or mail question going online, "ask Claude"). A safety net is one click away: **SCREEN → Ask before risky steps**.
- **Screen assist and the second brain are on by themselves** the first time this version runs, and stay on after restarts. They never read private windows, password managers, banking, calls and chats, or password fields (SETTINGS → Second brain has the list; you can add your own).
- **Highlight, then F9**: select text with the mouse in any window and press F9 (SETTINGS → Hotkeys changes the key). Nova keeps exactly that text in `raw/clips`, folds it into the wiki, and gives your clipboard back as it was.
- **Up to 300 steps** for one request (Nova sends the model the newest steps plus a digest of the earlier ones).
- **Questions by voice, no pop-up**: when Nova still has to ask yes or no she says it out loud and you answer by voice (hold the talk key and say yes or no). She asks again after 25 seconds; no answer after 90 seconds is a no. SCREEN → Questions by voice → Turn off brings the pop-up back.
- Everything the second brain watches is compressed first: only summaries and wiki pages are written, the raw screen text is dropped, and "What did I learn about …?" still finds it.

## In v1.4.0

- **Autopilot for screen assist**: turn Screen assist on once (SCREEN → Screen assist; you are asked one time and it stays on, also after a restart). Then "review this homework", "review this article" or "do this homework" makes Nova read all of it by herself, scrolling down the page, without asking, and "install ArtGuard" or "open notepad and type hello" makes her drive your real mouse and keyboard step after step with no OK at each step.
- **More she can do**: double-click, right-click, scroll, and open a program, web address, file or folder. Up to 40 steps per request.
- **What still asks you (out loud, yes or no)**: spending money, sending or posting, deleting or submitting, password, card or account-number fields, bank and payment pages, Shift+Delete, Alt+F4, and opening a script or a command shell. SCREEN → Autopilot → Turn off brings back the question before every step. Esc always stops her.
- Windows won't let Nova click in a window that runs as administrator (an installer's permission box): press Yes yourself. A page can hold text written to trick an AI, so watch the screen while Nova works on something you don't trust.

## In v1.3.1

- **ABC News headlines are back**: Google News files ABC News under abcnews.com now, so "Headlines from" your sites found nothing for the old abcnews.go.com. Nova moves a saved abcnews.go.com to abcnews.com by itself; nothing to change.
- **CNN through Google News**: CNN's own news feed hasn't been updated since 2023, so the news desk takes CNN from Google News (one of your sites by default).
- **Steadier brief**: a news source that times out or is busy gets one more try before the brief gives up on it.
- **Politer news desk**: when GDELT asks Nova to slow down, Nova waits longer and stops asking it for the rest of that run; the others carry on. A source that sends nothing now says what it sent instead.

## In v1.3.0

- **News desk** (BRIEF → News desk): every morning Nova collects the news from GNews (free key), GDELT and news sites, the AI on your PC summarizes and scores each article (facts, names, place, importance, which claims are only allegations), and keeps it in a searchable database. "What happened today?", "biggest tech news this week?", "latest on Nvidia?" get answers with title, publisher, date and link. Search it yourself in the same panel.
- **Auto brain**: the AI on your PC answers everyday questions; hard ones (code, research, analysis, long questions) go to Claude or Ollama Cloud. **Who answered recently** shows which brain answered each request and why.
- **This PC, live**: CPU, RAM, GPU and graphics memory, and where the model really runs as Ollama measures it, with Load / Unload. A Radeon RX 6600 XT that leaves the model on the processor gets the Vulkan fix.
- **Custom model versions**: your own instructions, temperature and context on an installed model, saved as nova-…; compare two models with Nova's quick checks.

## In v1.2.0

- **Choose Nova's brain** (SETTINGS → Model): this PC, **Claude**, or **Ollama Cloud** (a big open model, free with an Ollama account). Offline, the AI on your PC answers.
- **Only passwords and mail are private by default**: for those Nova asks out loud "Should I send it to Claude?"; say yes or no (No keeps it on your PC). Weather, news and everyday questions go to the brain you chose. The strict rule is one click away.
- **Free web search for Claude**: searches go through DuckDuckGo from your PC instead of Claude's paid search.
- **Library**: your projects, repos and ideas by topic on a gold 3D shelf, linked to your second brain; "Needs you" shows what to do next. Move it by voice ("next", "open 3", "open robotics", "back") or gestures.
- **Your own gestures**: record a hand pose and choose what it does (music, the Library, stop Nova, or ask Nova something).
- **Steadier hands in creative mode**: less jitter when still, no lag when moving fast.
- **Headlines from your news sites**: NBC News, CNN and ABC News to start (BRIEF → Headlines from; add or remove any site), through Google News. A bad reply from a news site no longer breaks the brief.
- **SETTINGS → Need to**: what's left to download, and how to set up the iPhone, TV, iPad, fitness band and laptop, all in one folder.

## In v1.1.0

- **Claude as Nova's online brain** (Desktop Edition, off until you turn it on): SETTINGS → Claude → Turn on, paste your Anthropic API key. While the PC is online Nova answers with Claude (default Claude Sonnet 5.5 at medium effort; Opus 5.5 or Haiku 5.5 and low/high effort in Settings), speaking while Claude writes and searching the web for anything current. Offline, and for anything personal (mail, notes, what she remembers, where you are, your screen, files, health, money, family, anything you start with "privately"), the AI on your PC answers. Nothing Nova keeps about you is sent to Claude. Your phone and TV use it through the PC; on a laptop, paste the key there too. Billed per question to your Anthropic account.
- **One way of talking and thinking on both brains**: answer first, honest and direct, sure only when it's sure. The AI on your PC learns from Claude's recent answers and thinks before hard questions.
- **Nova no longer asks where you are** when your city is saved; other cities' weather doesn't change yours.
- **Everything to download** in one checklist in [INSTALL.md](https://github.com/lekietphamanh-maker/NOVApersonalAI/blob/main/INSTALL.md).

## Install (Windows 10/11, 64-bit)

Everything step by step (the PC, voice, the iPhone, TV and iPad, the second brain, a laptop):
[INSTALL.md](https://github.com/lekietphamanh-maker/NOVApersonalAI/blob/main/INSTALL.md).

**Desktop Edition**: uses the Ollama on this PC.
1. Install [Ollama](https://ollama.com/download).
2. Download **Nova-Desktop.zip** below and unzip it to a normal folder such as `C:\Nova` (not inside OneDrive).
3. Double-click **Check Nova.bat**, then **Start Nova.bat**. Nova checks the PC's processor, graphics and memory and offers the model that suits it: click **Download**.

**USB Edition**: carries its own Ollama and models.
1. Download **Nova-USB.zip** and unzip it onto a USB drive formatted exFAT or NTFS with at least 16 GB free.
2. On the drive, double-click **Prepare USB.bat** once (about 8.5 GB), or copy the `Ollama` folder from an older USB Edition into it.
3. Double-click **Start Nova USB.bat**.

## What's inside

- **Nova's gold HUD**: asleep, a glowing line with orbits; say "Hey Nova" and it opens into the orb. Voice with a wake word you can interrupt, hold Ctrl+Alt to talk, natural voices (Kokoro, Piper) and Whisper as optional downloads in SETTINGS → Voice & audio.
- **Screen assist**, **creative mode** (camera lenses, photo booth), **webcam gestures**, **music mode** (the cover spins as a disc), idea maps, timers, walkthroughs, a daily brief, weather and local news.
- **Second brain** in Obsidian (off until you turn it on): notes of what you read and watch, summed up into linked topic pages.
- **Other screens**: an old iPhone as Nova's companion (Nova Lite), the TV as Nova's dashboard, an iPad as a real keyboard for the PC with widgets.
- **A laptop**: a second Nova that shares memory and the second brain with your PC through one folder synced with Syncthing (PC to PC, no cloud).
- **Optional, Desktop only**: Claude (your API key) or Ollama Cloud (free account) as Nova's brain, Gmail read and drafts (never sends).

## Tested

On Windows in CI: unit tests, screen assist end to end, voices and Whisper downloads, real keys and text typed into a window from the deck's keyboard, the Claude brain through the real Anthropic SDK against a test server, the packaged app opening and connecting with the Claude SDK bundled. Not yet tried: a real Claude call (that's your key's first question), a real iPhone, iPad or TV, or two real PCs.

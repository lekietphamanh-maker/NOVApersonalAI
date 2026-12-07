# Nova

An offline-first voice assistant for Windows. Say **"Hey Nova"** or hold **Ctrl+Alt** and talk: she hears you, sees your screen, answers out loud and can work your PC for you. The AI runs on your own PC by default; online brains are opt-in.

## Install

1. Install [Ollama](https://ollama.com/download).
2. Download **Nova-Setup.exe** from the [latest release](../../releases/latest) and run it (no admin needed).
3. Start Nova and click **Download** on the model she suggests for your PC.

**On a Mac** (Apple silicon): most of Nova runs there too, from source for now; see [INSTALL.md part I](INSTALL.md#i-nova-on-a-mac-apple-silicon-15-min).

Everything else is set up from inside Nova: **SETTINGS → Need to** has step-by-step folders for each feature. The full guide is in [INSTALL.md](INSTALL.md). Updates download in the background and install when you click **Restart to update**.

## What she does

| | |
|---|---|
| **Voice** | Wake word, hold-to-talk, and cut her off any time — say "Hey Nova", or just "stop" / "wait" over her and she holds. She never hears her own voice, or a movie, video or music playing on your speakers, back through the mic (Windows: system audio is cancelled locally, never saved or sent). Whisper speech recognition and natural voices (Kokoro, Piper), all on your PC. |
| **Roommasters** | Six AIs live in Nova, one per orbit room: Dia (today), Memo (brain), Geo (world), Iris (vision), Faba (forge), Max (advance). Each has its own name, voice, brain (Nova's, this PC only, Auto or its own online brain: Brain & voice in its room), thread and notebook (vault → `rooms/`), and strictly its own functions; they share Nova's knowledge. Nova hands each job to the right one. "Dia, bring Geo in" puts both on one screen: Geo does his part, posts it on the board, Dia answers. "End the link" closes it. **Each room is a world the Roommaster lives in**: its avatar in the middle, drawn in 3D with three.js (Dia's neural web, Memo's stardust humanoid over wave mountains, Geo's gold globe in a HUD dial, Iris's eye in a scan grid, Faba's ribbon orb, Max's beating heart under a radar sweep) with its functions orbiting it as satellites. Tap one, or say it ("Geo, god's eye", "Memo, galaxy"): it flies into the avatar and opens; the avatar docks in the corner while you use it, and tap it to come back. A function the Roommaster runs lights up on its orbit. Sentry orbits Max only while Max mode is on. |
| **Screen assist** | Reads the app you're in, points, highlights, and drives the mouse and keyboard step by step. Esc stops her. |
| **Brains** | The model on your PC, or Claude (your Claude plan via Claude Code, or an API key), or Ollama Cloud. Auto mode sends only hard questions online. On this PC, [Edge0](https://github.com/Edge0-AI/Edge0) can answer instead of Ollama: a 35B model in about 3.5 GB of RAM (Settings → Nova's brain → Edge0); Ollama answers while it is busy or off. |
| **Google** | Gmail (read and draft, never send), Calendar, Drive (read-only). Also served to Claude Code and Claude Desktop over MCP. |
| **Map** | A satellite map from the whole Earth down to houses (Wilmington, NC kept on your PC, so it works offline there), with Nova's God's Eye: live flights, satellites on their real orbits, quakes, storms, fires, news, US weather radar, NASA's daily picture, FLIR / night-vision / CRT looks. The gold globe and the route map are its other two modes. The real God's Eye View opens from a button. |
| **World** | The gold globe: earthquakes, disaster alerts, storms, fires, volcanoes and news by country. "What's happening in Japan?" **Locate** (Geo → Locate, or "Geo, where was this taken?"): drop, paste or pick a photo (JPG, PNG, WEBP), or send it on Telegram, and Geo works out where it was taken from what is in the picture: signs, landmarks, buildings, road markings, plants, terrain. You get a pin, a radius and how sure (exact, nearby, area, unknown), with an evidence card per clue; the globe flies there and draws the circle. Faces, bodies and number plates never count. The photo is cleaned of GPS and camera details first (Nova warns you when it carried GPS), kept in memory only, and looked at by the vision model on your PC; Claude looks only if you say yes. |
| **Knowledge** | Second brain in Obsidian, shown as a galaxy: Planetary (topics, people and projects on orbits by year, "20 notes · 3 to link") and All links, with a year filter, gold light-up and five themes. A Library of your projects and ideas, a daily news desk with sources, a daily brief with a watch on the apps beside Nova and Wilmington's official news. Offline: Wikipedia on your PC (Kiwix ZIM files) and search of your own notes by meaning. AI Priming: one note per recurring job (vault → `priming/`) lists the notes it needs; say the job's phrase ("weekly review") and the model on your PC reads them first. |
| **Routes** | The fastest way from A to B with stops, worked out on your PC from OpenStreetMap roads, the search animated on the map. Keep a city's roads for offline use. |
| **Apps** | Instant commands with no AI (timers, volume, media, open apps). Real Word, Excel and PowerPoint files; OBS (record, stream, scenes); VS Code. Clicking on the screen is the fallback. |
| **Workplace** | One board for notes, sketches, pictures, files and your idea maps (Notes lives here now), projected as holograms; Nova reads, highlights and explains it. Paste a build video (YouTube, Instagram, TikTok...) and she reads it: a rough 3D model of the thing and an anatomy of its parts go on the board, then she offers to start a project and asks what she needs to scope it. **Immersive** (button, or "go immersive") turns every monitor into a window onto one room behind the glass: the webcam follows your head, the board's models, pictures and notes float in it, and angled side monitors wrap around you (press `[` / `]` on a side screen to match its angle). |
| **Work** | Reminders, timers, skills (tasks run by phrase or schedule), long jobs and builds handed to Claude Code, Discover (GitHub picks studied read-only). |
| **Rea** | Reverse engineering with REA through Claude Code: the app drawn as a blueprint of its parts; click a part for what was found. Second engine **RAE** (pick it in the form, or "capture the API of …"): turns a website into a ready-to-run API client, in its own headless browser. Reports in the Library. |
| **Shannon** | An AI pentester on your own app: it attacks it for real and reports only proven holes, with proof and fix, on a mission board. Your apps on this PC or home network only. |
| **Creative mode** | Webcam mirror with hand-controlled 3D holograms, camera lenses, photo booth. **3D: Window** (H) tracks your head so the screen acts as a window: the holograms move like real things as you lean or step aside. **Holo AR** (Iris → Camera, on by default): your hand hides the holograms behind it, a hologram can stand on your open palm or above an object you show (**A**), and holding your palm open puts a layered menu on your fingertips (thumb to index: **CONTROL** — anchor, spin, 3D; middle: **ADD** — tap to add a shape, hold for the shape tab; ring: **PEN**; pinky: **UNDO** — tap to undo, hold to clear everything). "Iris, put it on my hand", "spin it", "hand in front off". **Throw** a hologram (fling and let go: it flies, falls and bounces; fling it hard off an edge or into the **bin**, whose lid opens as it comes near, and it is deleted), **Particles** style (W) with a fist that pulls the cloud into a knot and an open palm that restores it, **Edit** (G) to drag its 8 corner handles and pick a colour on the wheel, **Record path** (R) to record a move and loop it. **Pen** (P) writes on the screen: pinch and move (or drag the mouse), Backspace undoes, "Iris, erase" wipes it; a brief pinch flicker won't break the stroke. Draw a circle, square or triangle as one stroke and make a fist (or press Enter, or "Iris, cast it") to cast a flat **2D** form where you drew it — the stroke glows when it reads right, and a near miss shows a hint. **Dimensions**: hold a form with one hand and raise 1–5 fingers on the other — 1 a line, 2 flat, 3 solid, 4/5 the turning shadow of a 4D/5D shape, with an **nD** label beside it. **Your sigils** (Sigils): record your own mark and bind it to a shape. |
| **Other screens** | Telegram from anywhere (even with the PC off, via your own Cloudflare relay), an old iPhone as a companion, the TV as a dashboard, the iPad as a keyboard and widget deck or as HoloKeys (the Iron Man glass keyboard, its fan opening pop-up widgets), a second laptop sharing memory. |
| **Advance mode** | Separate apps beside Nova: Shadowbroker (every function, Nova can ask its agent channel), the real God's Eye View, OpenProject and others, each downloaded only when you say so. **Footprint** (Max → Footprint, behind Max mode and the BugHunter consent): audit what the public internet shows about you, from the usernames, emails, phone and domains you set in Settings → Footprint: accounts on 460+ sites (Sherlock's list) with a 0–100 confidence each, breach names and dates (XposedOrNot), Gravatar, Wayback history, and for domains and IPs you own: DNS, registration, certificates and subdomains, open ports and blocklists. You get a graph, a timeline, a fix checklist and a report in the Library. **Person** searches public accounts for a name, username or email when you start it, with the reason you pick kept in the case. It never finds an address or a location, never watches anyone over time, never shows leaked data, never says who owns a phone number (only its country, carrier and line type), and stops if the profiles point to a child. Idea after [OsintHunter](https://github.com/letox4/OsintHunter) (MIT); site list from [Sherlock](https://github.com/sherlock-project/sherlock) (MIT). |

## Privacy

- By default nothing leaves your PC: the model, speech recognition and voices run locally.
- Online brains are off until you choose one. Passwords and mail questions are asked about out loud before they go online. Start with "privately" to keep any question local. A job you primed (AI Priming) always stays on your PC, and the online brains never read the priming notes or a Roommaster's notebook.
- A photo you ask Geo to locate is held in memory only, stripped of GPS and camera details before any model sees it, and goes to Claude only after you say yes (never under the "personal" privacy setting). Footprint runs only when you start it, checks public sources, and keeps its cases on your PC.
- Web searches send only the search words. The world feeds, map tiles, flights and satellite data get plain requests, with nothing about you.
- Code from GitHub goes into Nova only when you ask for it (and Nova says first when its licence is AGPL). Apps like Shadowbroker and God's Eye View run beside Nova, downloaded only after you say yes; none of their code is in Nova.
- Secrets (API keys, the Google sign-in, the Telegram and GitHub tokens) stay on your PC, sealed for your account (Windows DPAPI; the Keychain on the Mac). The phone and TV pairing codes, the local certificate's key and the MCP key file are plain files in your user folder. None are in this repository.

## Build from source

Python 3.14 on Windows:

```powershell
py -m pip install -r requirements.txt
py -m unittest discover -s tests
run.bat
```

Releases are built by the `build` workflow (Actions → build → Run workflow with a version).



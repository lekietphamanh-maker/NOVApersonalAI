# Chart

Stack: plain HTML, CSS and JavaScript (ES modules), three.js and MediaPipe vendored; served by Nova's own Python server into an Edge app window
Platforms: Windows desktop (main), macOS desktop, phone/iPad/TV companion pages (`phone/`)
Visits: on

## Top tasks
1. Talk to Nova (voice or the chat box) and get an answer or an action, from the home orb (`ui/index.html`).
2. Open a room or tab (Galaxy, Library, Trading, Shannon, Building, Workplace, Settings) from the orbit rings.
3. Make and move holograms with hands in Creative / Iris / Hand Music (`creative/index.html`).

## Users and context
One owner at his own desk, often hands-busy (gestures, voice), across several monitors; on the phone or iPad as a remote and keyboard.

## Brand
- Color: gold accent `rgb(255, 176, 64)` (`--accent` in `ui/hud.css`) on near-black `#040608`; Iris uses its own mint theme; Shannon a dark purple stage.
- Type: Rajdhani (headings), JetBrains Mono (HUD labels, data), Segoe UI Variable (body text).
- Keep: the gold HUD: glow, tracked uppercase labels, status dots, glass panels, pulsing orb and rings. The Nova orb (`ui/core.js`) is never changed. Rooms, Roommasters and their Norse avatars, the galaxy, Hand Music, Iris, Workplace, Trading, Shannon, REA, Anatomy and the Network panel are brand surfaces.
- Style: none (Nova's own HUD), 2026-12-09.

## Accepted
- tracked-caps-label, glow-shadow, status-dot, glass-everywhere, decorative-pulse, animate-layout, hover-scale: the gold HUD look is the brand. Owner direction, 2026-12-09 (S1).
- template-punctuation: "·" separators are Nova's house style; board pin texts are reference data. 2026-12-09.
- welcome-back: "Hi, <owner>" on the TV and the "Hello, LED" first mission are content, not filler. 2026-12-09.
- zoom-disabled on `phone/deck.html` and `phone/holokeys.html`: control surfaces where pinch-zoom would break typing. 2026-12-09.
- slop-gradient at `ui/lab.css` Shannon stage: Shannon's purple look, kept unless the owner says otherwise. 2026-12-09.
- invented-stat at `creative/index.html` Hand Music volume: a live slider value. 2026-12-09.
- reduced-motion in `ui/build.css`, `ui/satellite.css`, `ui/lab.css`: the HUD page also loads `ui/hud.css`, whose global rule stops every animation for reduced motion. 2026-12-11 (S13).
- focus-removed where a border or background takes the outline's place on focus (`ui/lab.css`, `ui/library.css` search box, map canvas, galaxy and deck fields, the bench canvas). 2026-12-11 (S13).
- emoji-icon where the emoji is the thing being described: hand-sign emoji in gesture help (👍 👎 ✊ 🤟 ✌) and the phone page's 🎤, which is the keyboard's own mic key. Owner, 2026-12-12.

## Treatment direction (fix order, smallest first)
1. Accessibility: every input gets an accessible name (no visual change); `prefers-reduced-motion` fallback in CSS; focus styles where hover has one; a visible focus on the World list.
2. Lying labels: source or soften the Raspberry Pi claim.
3. Copy: the "pipe a script into PowerShell" help line gets the safer download-page path first.
4. Taste calls for the owner (not changed without a yes): emoji on the Hand Music / Photo / Link buttons.
5. Healthy surfaces are left alone.

Done in S13 (2026-12-11): 1–3. Every placeholder-only input on the HUD and the phone pages has an aria-label; the creative and phone pages got the global reduced-motion rule; focus matches hover on the creative buttons, Building's saved list and the bench buttons; World's list shows a gold bar on keyboard focus; the Pi fact no longer says "40 times"; the Claude Code line names the download page before the PowerShell one-liner. 4 done 2026-12-12 (owner: swap): the Photo, Hand Music and Link buttons, the Hand Music heading and the creative help lines lost their emoji and keep their words; the orb ring's own icons stay.

## Off limits
- `ui/core.js` (the Nova orb): never changed.
- `workplace.py`, `workplace_actions.py`, `ui/workplace.js`, `ui/workplace.css`, `tests/test_workplace.py`: listed only while Claude Code's Workplace work is open.
- Moving or removing any control recorded in `.unslop-anything/wiring.json` without the owner's yes.

// One frame clock for the whole HUD. About thirty animation loops (the orb, rings, avatars, globe, galaxy, labs) each
// asked the browser for every frame, so on a 240 Hz monitor every one of them redrew 240 times a second. This module
// is loaded before everything else and wraps requestAnimationFrame once:
//  - all callbacks run together, at most DECOR_FPS times a second (the browser frame they land on is still a real
//    vsync frame, so motion stays smooth);
//  - nothing runs while the HUD is paused (creative mode covers it; creative runs in its own frame at full speed);
//  - `quality` drops toward MIN_QUALITY when the frames get expensive and climbs back when they are cheap, so
//    particle-heavy drawings can draw fewer particles instead of dropping frames.
// Code that must follow the display at full speed (none in the HUD today) can ask for it with fullSpeed(true).

const DECOR_FPS = 60;
const BUDGET_MS = 9;          // work per frame above this lowers the quality
const MIN_QUALITY = 0.35;

const nativeRequest = window.requestAnimationFrame.bind(window);
const nativeCancel = window.cancelAnimationFrame.bind(window);

let queue = new Map();        // id -> callback, for the next shared frame
let nextId = 1, nativeHandle = 0, lastRun = -Infinity, lastNative = 0, nativeInterval = 1000 / 60;
let paused = false, fullSpeedHolds = 0;
const stats = { frames: 0, callbacks: 0, workMs: 0, since: performance.now() };

export const frameClock = {
  quality: 1,
  stats,
  pause(on) { paused = Boolean(on); if (!paused) wake(); },
  isPaused: () => paused,
  fullSpeed(on) { fullSpeedHolds = Math.max(0, fullSpeedHolds + (on ? 1 : -1)); },
  resetStats() { Object.assign(stats, { frames: 0, callbacks: 0, workMs: 0, since: performance.now() }); },
};

function wake() {
  if (!nativeHandle && queue.size && !paused) nativeHandle = nativeRequest(tick);
}

function tick(now) {
  nativeHandle = 0;
  if (lastNative) nativeInterval += (Math.min(100, now - lastNative) - nativeInterval) * 0.1;
  lastNative = now;
  if (paused) return;  // resumes from pause(false); queued callbacks wait
  // run when the next display frame would be later than the target, so 240 Hz runs every 4th frame, 144 Hz every 2nd
  if (!fullSpeedHolds && now - lastRun < 1000 / DECOR_FPS - nativeInterval / 2) { wake(); return; }
  lastRun = now;
  const due = queue;
  queue = new Map();
  const started = performance.now();
  for (const callback of due.values()) {
    try { callback(now); } catch (error) { setTimeout(() => { throw error; }); }  // one broken loop never stops the rest
  }
  const work = performance.now() - started;
  frameClock.quality = Math.max(MIN_QUALITY, Math.min(1, frameClock.quality + (work > BUDGET_MS ? -0.04 : 0.01)));
  stats.frames += 1; stats.callbacks += due.size; stats.workMs += work;
  wake();
}

window.requestAnimationFrame = (callback) => {
  const id = nextId++;
  queue.set(id, callback);
  wake();
  return id;
};
window.cancelAnimationFrame = (id) => {
  queue.delete(id);
  if (!queue.size && nativeHandle) { nativeCancel(nativeHandle); nativeHandle = 0; }
};
window.novaFrames = frameClock;

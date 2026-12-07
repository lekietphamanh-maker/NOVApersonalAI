// The immersive view's geometry, in meters. Every monitor is a window into one shared room, seen from where the
// owner's eyes are: the frustum runs from the eye through that screen's own corners, and the camera faces the
// screen's normal (generalized perspective projection, Kooima 2008). Screens at an angle to each other then join up
// into one continuous view instead of each showing its own flat picture.
//
// World axes: +x to the owner's right, +y up, +z out of the main screen toward the owner. The main screen lies in
// z = 0, the room is behind it (z < 0), the eye in front (z > 0).

export const NEAR = 0.02;
export const FAR = 12;
const FACE_WIDTH_M = 0.145;              // the face mesh's cheek-to-cheek width on an adult
const WEBCAM_HFOV_DEGREES = 66;          // a typical webcam; a wrong guess scales depth a little, nothing breaks
const NEAREST_EYE_M = 0.25, FARTHEST_EYE_M = 2;

const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
const scale = (a, s) => [a[0] * s, a[1] * s, a[2] * s];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const unit = (a) => scale(a, 1 / (Math.hypot(...a) || 1));

/** A screen's axes: right along its bottom edge, up along its left edge, normal out of its face toward the viewer. */
export function screenAxes({ pa, pb, pc }) {
  const right = unit(sub(pb, pa)), up = unit(sub(pc, pa));
  return { right, up, normal: unit(cross(right, up)) };
}

/** The frustum from `eye` through the screen's corners (pa lower-left, pb lower-right, pc upper-left), as bounds on
 * the near plane, plus the camera's axes (it looks along -normal). Null when the eye is on or behind the screen. */
export function screenFrustum(screen, eye, near = NEAR) {
  const axes = screenAxes(screen);
  const toA = sub(screen.pa, eye), toB = sub(screen.pb, eye), toC = sub(screen.pc, eye);
  const distance = -dot(toA, axes.normal);
  if (!(distance > 1e-4)) return null;
  const k = near / distance;
  return { left: dot(axes.right, toA) * k, right: dot(axes.right, toB) * k,
    bottom: dot(axes.up, toA) * k, top: dot(axes.up, toC) * k, axes };
}

/** Where the eye is, from the face the webcam sees. face: nose position and face width as shares of the video frame
 * (unmirrored, as MediaPipe gives them); camera: the webcam's position; aspect: the video's width / height. The
 * distance comes from how wide the face looks, so no calibration is needed. Null without a usable face. */
export function eyeFromFace(face, camera, aspect, hfovDegrees = WEBCAM_HFOV_DEGREES) {
  if (!face || !(face.width > 0.01)) return null;
  const halfWidth = Math.tan((hfovDegrees * Math.PI) / 360);
  const halfHeight = halfWidth / (aspect || 16 / 9);
  const distance = Math.min(FARTHEST_EYE_M, Math.max(NEAREST_EYE_M, FACE_WIDTH_M / (face.width * 2 * halfWidth)));
  return [camera[0] + (0.5 - face.noseX) * 2 * distance * halfWidth,   // their right is the image's left
    camera[1] - (face.noseY - 0.5) * 2 * distance * halfHeight,
    camera[2] + distance];
}

/** `count` places spread evenly across all the screens, `depth` meters behind the glass, each facing out of its
 * screen: so on side monitors turned inward, what's placed there sits behind those monitors and faces the owner. */
export function slotsBehindScreens(screens, count, depth) {
  const lengths = screens.map((screen) => Math.hypot(...sub(screen.pb, screen.pa)));
  const total = lengths.reduce((sum, length) => sum + length, 0);
  if (!count || !total) return [];
  const ordered = screens.map((screen, i) => ({ screen, length: lengths[i] }))
    .sort((a, b) => (a.screen.pa[0] + a.screen.pb[0]) - (b.screen.pa[0] + b.screen.pb[0]));
  return Array.from({ length: count }, (_, slot) => {
    let along = ((slot + 0.5) / count) * total;
    const { screen, length } = ordered.find((entry) => (along -= entry.length) <= 1e-9) ?? ordered.at(-1);
    const t = Math.min(1, Math.max(0, (along + length) / length));
    const axes = screenAxes(screen);
    const middleHeight = (screen.pc[1] - screen.pa[1]) / 2;
    const onGlass = add(add(screen.pa, scale(sub(screen.pb, screen.pa), t)), [0, middleHeight, 0]);
    return { position: sub(onGlass, scale(axes.normal, depth)), normal: axes.normal };
  });
}

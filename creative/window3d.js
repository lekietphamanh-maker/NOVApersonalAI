// Head-tracked "window" view: the screen acts as a window and the holograms sit just behind it. The camera stands
// where your eyes are and looks straight through the screen with an off-axis (asymmetric) frustum, the head-coupled
// perspective idea. Turning the camera instead would only look like the scene rotating.

export const SCREEN_Z = 2;          // the screen plane, a little in front of the holograms (they live around z = 0)
export const EYE_DISTANCE = 6;      // world units from the eye to the screen when you sit as you did at the start
const SIDEWAYS_GAIN = 2.4;          // head at the edge of the webcam's view ≈ the eye 1.2 screen-widths to the side
const NEAREST = 0.5, FARTHEST = 2;  // eye distance limits, as shares of EYE_DISTANCE
const BASELINE_SAMPLES = 20;        // face sizes averaged to learn how far you usually sit

/** The screen's half size in world units. With the eye at its usual place, the frame at z = 0 matches the plain
 * camera's (field of view fovDegrees, standing SCREEN_Z + EYE_DISTANCE away). */
export function screenHalfSize(fovDegrees, aspect) {
  const halfHeight = EYE_DISTANCE * Math.tan((fovDegrees * Math.PI) / 360);
  return { halfWidth: halfHeight * aspect, halfHeight };
}

/** Learns your usual face size; afterwards a bigger face means you leaned in. */
export function createDistanceBaseline() {
  const samples = [];
  return {
    add(faceWidth) { if (faceWidth > 0 && samples.length < BASELINE_SAMPLES) samples.push(faceWidth); },
    get value() { return samples.length ? samples.reduce((sum, width) => sum + width, 0) / samples.length : 0; },
  };
}

/** Where the eye is, in world units. head: the smoothed nose offset from the webcam's centre (about ±0.5). */
export function eyeFromHead(head, faceWidth, baseline, half) {
  const ratio = faceWidth > 0 && baseline > 0 ? baseline / faceWidth : 1;
  const distance = EYE_DISTANCE * Math.min(FARTHEST, Math.max(NEAREST, ratio));
  return { x: head.x * half.halfWidth * SIDEWAYS_GAIN, y: -head.y * half.halfHeight * SIDEWAYS_GAIN, z: SCREEN_Z + distance };
}

/** The near-plane bounds of the frustum from the eye through the screen's edges. */
export function windowFrustum(eye, half, near) {
  const scale = near / (eye.z - SCREEN_Z);
  return {
    left: (-half.halfWidth - eye.x) * scale,
    right: (half.halfWidth - eye.x) * scale,
    top: (half.halfHeight - eye.y) * scale,
    bottom: (-half.halfHeight - eye.y) * scale,
  };
}

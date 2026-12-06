// Geo's photo locator on the globe: the confidence circle sits at the radius around the pin, the zoom closes in for
// small circles, the radius reads in metres or kilometres, and only JPG, PNG or WEBP files are picked from a drop.
import { test } from "node:test";
import assert from "node:assert/strict";
import { circlePoints, zoomForRadius } from "../ui/world.js";
import { pickPhoto, radiusText } from "../ui/locate.js";

const EARTH_KM = 6371;
function kmBetween([lon1, lat1], [lon2, lat2]) {
  const r = Math.PI / 180, a = Math.sin(((lat2 - lat1) * r) / 2) ** 2
    + Math.cos(lat1 * r) * Math.cos(lat2 * r) * Math.sin(((lon2 - lon1) * r) / 2) ** 2;
  return 2 * EARTH_KM * Math.asin(Math.sqrt(a));
}

test("the confidence circle is the radius away from the pin all the way round, and closes", () => {
  for (const [lat, lon, km] of [[40.44, -80.0, 0.12], [64.1, -21.9, 10], [-33.9, 151.2, 600], [10, 179.9, 50]]) {
    const points = circlePoints(lat, lon, km, 36);
    assert.equal(points.length, 37);
    for (const point of points) {
      assert.ok(Math.abs(kmBetween([lon, lat], point) - km) < km * 0.01 + 1e-6, `${lat},${lon} ${km} km`);
      assert.ok(point[0] >= -180 && point[0] <= 180, "longitude wraps at the date line");
    }
    assert.ok(kmBetween(points[0], points.at(-1)) < 1e-6);
  }
});

test("the globe zooms in closer for a smaller circle", () => {
  assert.ok(zoomForRadius(0.1) > zoomForRadius(50));
  assert.ok(zoomForRadius(50) > zoomForRadius(1000));
  assert.equal(zoomForRadius(0.1), 6);
  assert.equal(zoomForRadius(1e9), 1.4);
});

test("the radius reads in metres under a kilometre", () => {
  assert.equal(radiusText(0.12), "±120 m");
  assert.equal(radiusText(1), "±1 km");
  assert.equal(radiusText(12.34), "±12.3 km");
  assert.equal(radiusText(640.4), "±640 km");
  assert.equal(radiusText(NaN), "");
});

test("only a JPG, PNG or WEBP is picked from a drop or paste", () => {
  const gif = { type: "image/gif" }, pdf = { type: "application/pdf" }, webp = { type: "image/webp" };
  assert.equal(pickPhoto([pdf, gif, webp]), webp);
  assert.equal(pickPhoto([gif]), null);
  assert.equal(pickPhoto(null), null);
});

// node --test mods.test.ts : base + différence redonne le fix, et tout couper redonne la base
import assert from "node:assert/strict";
import { test } from "node:test";
import { blend, changes, subtract } from "./src/mods.ts";

const image = (n: number) =>
  new Uint8ClampedArray(
    Array.from({ length: n * 4 }, (_, i) =>
      i % 4 === 3 ? 255 : Math.random() * 256,
    ),
  );
test("pixels", () => {
  const base = image(500),
    a = base.slice(),
    b = base.slice();
  for (let i = 0; i < 400; i++) if (i % 4 !== 3) a[i] = Math.random() * 256;
  for (let i = 1200; i < 1600; i++) if (i % 4 !== 3) b[i] = 255 - b[i];
  const A = changes(base, a),
    B = changes(base, b);
  assert.deepEqual(blend(base, []), base);
  const near = (x: Uint8ClampedArray, y: Uint8ClampedArray) =>
    x.every((v, i) => Math.abs(v - y[i]) <= 1);
  assert.ok(near(blend(base, [A]), a));
  const both = blend(base, [A, B]);
  assert.ok(
    near(both.slice(0, 400), a.slice(0, 400)) &&
      near(both.slice(1200, 1600), b.slice(1200, 1600)),
  );
  assert.deepEqual(both, blend(base, [B, A])); // l'ordre ne compte pas
  assert.ok(A.index.length <= 100);
});
test("points", () => {
  const d = subtract([1, 2, 3], [1.5, 2, 1]);
  assert.deepEqual([...d], [0.5, 0, -2]);
});

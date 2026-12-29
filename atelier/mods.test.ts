// node --test mods.test.ts : base + différence redonne le fix, et tout couper redonne la base
import assert from "node:assert/strict";
import { test } from "node:test";
import { blend, changes, subtract } from "./src/mods.ts";
import { moves } from "./src/face.ts";
import { segmentKey } from "./src/family.ts";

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
test("force", () => {
  const base = new Uint8ClampedArray([100, 100, 100, 255]),
    fix = new Uint8ClampedArray([140, 100, 60, 255]),
    d = changes(base, fix);
  assert.deepEqual(
    [...blend(base, [{ ...d, force: 0.5 }])],
    [120, 100, 80, 255],
  );
  assert.deepEqual(blend(base, [{ ...d, force: 0 }]), base);
});
test("le remplissage recouvre les trous des autres fix", () => {
  const px = (...v: number[]) =>
      new Uint8ClampedArray(v.flatMap((n) => [n, n, n, 255])),
    base = px(0, 200, 200),
    other = { ...changes(base, px(90, 5, 180)) }, // trou noir et retouche légère
    fill = { ...changes(base, px(150, 200, 200)), cover: true };
  for (const layers of [
    [other, fill],
    [fill, other],
  ])
    assert.deepEqual(blend(base, layers), px(150, 200, 180));
  assert.deepEqual(blend(base, [other]), px(90, 5, 180));
});
test("l'ordre compte sous un remplissage", () => {
  const px = (n: number) => new Uint8ClampedArray([n, n, n, 255]),
    base = px(100),
    adjust = changes(base, px(120)),
    fill = { ...changes(base, px(150)), cover: true };
  assert.deepEqual(blend(base, [adjust, fill]), px(150)); // recouvert
  assert.deepEqual(blend(base, [fill, adjust]), px(170)); // ajouté par-dessus
});

test("expressions", () => {
  const data = new Float32Array([1, 0, 0, 0, 2, 0]).buffer,
    shapes = {
      count: { head: 1 },
      morphs: [
        { id: "a", name: "A", group: "G", offsets: { head: 0, head_bump: 12 } },
      ],
    };
  assert.equal(moves(shapes, data, { a: 0 }, "head"), undefined);
  assert.deepEqual([...moves(shapes, data, { a: 0.5 }, "head")!], [0.5, 2, 0]);
  assert.deepEqual([...moves(shapes, data, { a: 1 }, "head")!], [1, 0, 0]);
  assert.equal(moves(shapes, data, { a: 1 }, "mouth"), undefined);
});
test("clé de segmentation", () => {
  assert.equal(
    segmentKey("hide", 40, ["Face skin", " Hair ", "!!"]),
    "seg_hide_40_face-skin_hair",
  );
});

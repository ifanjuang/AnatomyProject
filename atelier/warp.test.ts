// node --test warp.test.ts : déformations autour de l'axe du visage
import assert from "node:assert/strict";
import { test } from "node:test";
import { bake } from "./src/splat.ts";
import { active, bend, flat, local, type Warp } from "./src/warp.ts";

const axis = {
    centre: [0.01, 0.03, 0.01],
    x: [1, 0, 0],
    y: [0, 1, 0],
    z: [0, 0, 1],
    hauteur: 0.17,
  },
  warp = (k: number, v: number): Warp => ({
    axis,
    values: flat.map((_, i) => (i === k ? v : 0)),
  }),
  near = (a: number[], b: number[], e = 1e-9) =>
    a.forEach((v, i) => assert.ok(Math.abs(v - b[i]) < e, a + " / " + b));

test("rien à zéro, et le centre entre les pupilles ne bouge jamais", () => {
  assert.equal(active(warp(0, 0)), false);
  near(bend([0.05, -0.04, 0.02], warp(0, 0)), [0.05, -0.04, 0.02]);
  for (let k = 0; k < 8; k++)
    near(bend(axis.centre, warp(k, 0.3)), axis.centre);
});
test("trapèze : plus large en haut, plus étroit en bas", () => {
  const up = bend([0.05, 0.115, 0.01], warp(0, 0.2)),
    down = bend([0.05, -0.055, 0.01], warp(0, 0.2));
  near(up, [0.01 + 0.04 * 1.2, 0.115, 0.01]);
  near(down, [0.01 + 0.04 * 0.8, -0.055, 0.01]);
});
test("cisaillement : 45° décale d'autant que la hauteur", () => {
  near(bend([0.01, 0.08, 0.01], warp(2, 45)), [0.06, 0.08, 0.01]);
  near(bend([0.01, 0.08, 0.01], warp(3, 45)), [0.01, 0.08, 0.06]);
  near(bend([0.05, 0.03, 0.01], warp(4, 45)), [0.05, 0.07, 0.01]);
});
test("courbure : la longueur de l'axe est conservée", () => {
  let length = 0,
    last = axis.centre;
  for (let i = 1; i <= 2000; i++) {
    const p = bend([0.01, 0.03 + (0.4 * i) / 2000, 0.01], warp(5, 60));
    length += Math.hypot(...p.map((v, j) => v - last[j]));
    last = p;
  }
  assert.ok(Math.abs(length - 0.4) < 1e-6);
});
test("torsion : front et menton tournent en sens inverse, la ligne des yeux reste", () => {
  const w = warp(7, 90),
    side = (y: number) => bend([0.05, 0.03 + y, 0.01], w);
  near(side(0), [0.05, 0.03, 0.01]);
  const up = side(0.085),
    down = side(-0.085),
    s = 0.04 * Math.SQRT1_2;
  near(up, [0.01 + s, 0.115, 0.01 - s]);
  near(down, [0.01 + s, -0.055, 0.01 + s]);
  // un réglage enregistré avant la torsion donne le même résultat
  const old = { axis, values: [0.1, 0, 5, 0, 0, 10, 0] };
  near(
    bend([0.05, 0.1, 0.02], old),
    bend([0.05, 0.1, 0.02], { axis, values: [...old.values, 0] }),
  );
});
test("splat déformé : position et taille suivent, base et couleurs intactes", () => {
  const source = new ArrayBuffer(32),
    f = new Float32Array(source),
    u = new Uint8Array(source);
  f.set([0.05, 0.115, 0.01, 0.002, 0.002, 0.002]);
  u.set([1, 2, 3, 4, 255, 128, 128, 128], 24);
  const w = warp(0, 0.2),
    out = bake(source, [0, 0, 0, 0, 0, 0, 1, 1, 1], w),
    g = new Float32Array(out);
  near([...g.slice(0, 3)], bend([...f.slice(0, 3)], w), 1e-6);
  // surface du volume : le produit des tailles suit le déterminant local
  const m = local([...f.slice(0, 3)], w),
    det =
      m[0] * (m[4] * m[8] - m[5] * m[7]) -
      m[1] * (m[3] * m[8] - m[5] * m[6]) +
      m[2] * (m[3] * m[7] - m[4] * m[6]);
  assert.ok(Math.abs((g[3] * g[4] * g[5]) / 8e-9 / det - 1) < 1e-3);
  assert.deepEqual([...new Uint8Array(out).slice(24, 28)], [1, 2, 3, 4]);
  assert.ok(Math.abs(f[0] - 0.05) < 1e-7);
});

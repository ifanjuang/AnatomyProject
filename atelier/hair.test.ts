import { test } from "node:test";
import assert from "node:assert/strict";
import { comb, plain } from "./src/hair.ts";
const at = (f: (i: number, j: number) => number[]) =>
  new Float32Array(
    [0, 1, 2].flatMap((i) =>
      Array.from({ length: 40 }, (_, j) => f(i, j)).flat(),
    ),
  );
const points = at((i, j) => [
    0.01 * i + 0.002 * Math.sin(j / 5),
    0.1 - 0.004 * j,
    0.001 * j * (i + 1),
  ]),
  colors = at((i, j) => [0.2 + 0.1 * i, 0.1 + 0.001 * j, 0.05]);
const near = (a: Iterable<number>, b: number[], e = 3e-6) =>
  [...a].forEach((v, k) => assert.ok(Math.abs(v - b[k]) < e, `${v} ≠ ${b[k]}`));
test("réglages neutres : mèches inchangées", () => {
  const made = comb(points, colors, plain);
  near(made.points, [...points]);
  near(made.colors, [...colors]);
});
// valeurs produites par tete/coiffure.py (appliquer), qui écrit le fichier Unreal
test("mêmes mèches que l’export Unreal", () => {
  const made = comb(points, colors, {
    ...plain,
    couleur: "#204060",
    force: 40,
    saturation: 130,
    clarte: 10,
    frisottis: 60,
    longueur: 120,
  });
  const wanted = [
    [0.0, 0.1, 0.0, 0.179656, 0.096182, 0.079419],
    [0.007693, 0.004084, 0.04791, 0.274024, 0.118682, 0.08855],
    [0.023386, -0.09335, 0.132183, 0.369826, 0.132288, 0.096151],
  ];
  [0, 60, 119].forEach((n, k) => {
    near(made.points.slice(n * 3, n * 3 + 3), wanted[k].slice(0, 3), 2e-5);
    near(made.colors.slice(n * 3, n * 3 + 3), wanted[k].slice(3), 2e-5);
  });
  const half = comb(points, colors, { ...plain, longueur: 50 });
  near(half.points.slice(79 * 3, 80 * 3), [0.008631, 0.022, 0.039]);
});

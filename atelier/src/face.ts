import * as T from "three";

/** Expressions of a head: points moved by a weight between 0 and 1. */
export type Shape = {
  id: string;
  name: string;
  group: string;
  /** Byte offsets in the binary file; "_bump" is strongest half way. */
  offsets: Record<string, number>;
};
export type Shapes = {
  count: { head: number; mouth?: number };
  morphs: Shape[];
};
type Part = "head" | "mouth";

/** Sum of the active shapes for one part, or nothing. */
export function moves(
  shapes: Shapes,
  data: ArrayBuffer,
  weights: Record<string, number>,
  part: Part,
) {
  const n = shapes.count[part];
  if (!n) return undefined;
  let sum: Float32Array | undefined;
  for (const { id, offsets } of shapes.morphs) {
    const w = weights[id] ?? 0;
    if (!w) continue;
    for (const [key, k] of [
      [part, w],
      [part + "_bump", 4 * w * (1 - w)],
    ] as const) {
      if (!(key in offsets) || !k) continue;
      const d = new Float32Array(data, offsets[key], n * 3);
      sum ??= new Float32Array(n * 3);
      for (let i = 0; i < d.length; i++) sum[i] += d[i] * k;
    }
  }
  return sum;
}
/** Smooth normals, points at the same place sharing theirs: no line along the UV seams. */
export function smooth(
  position: ArrayLike<number>,
  index: ArrayLike<number>,
  weld: Uint32Array,
) {
  const sum = new Float32Array(position.length),
    p = (i: number, c: number) => position[i * 3 + c];
  for (let i = 0; i < index.length; i += 3) {
    const [a, b, c] = [index[i], index[i + 1], index[i + 2]],
      u = [0, 1, 2].map((k) => p(b, k) - p(a, k)),
      v = [0, 1, 2].map((k) => p(c, k) - p(a, k)),
      n = [
        u[1] * v[2] - u[2] * v[1],
        u[2] * v[0] - u[0] * v[2],
        u[0] * v[1] - u[1] * v[0],
      ];
    for (const q of [a, b, c])
      for (let k = 0; k < 3; k++) sum[weld[q] * 3 + k] += n[k];
  }
  const out = new Float32Array(position.length);
  for (let i = 0; i < weld.length; i++) {
    const o = weld[i] * 3,
      l = Math.hypot(sum[o], sum[o + 1], sum[o + 2]) || 1;
    for (let k = 0; k < 3; k++) out[i * 3 + k] = sum[o + k] / l;
  }
  return out;
}
export function welded(position: ArrayLike<number>) {
  const seen = new Map<string, number>(),
    weld = new Uint32Array(position.length / 3);
  for (let i = 0; i < weld.length; i++) {
    const key = [0, 1, 2].map((k) => position[i * 3 + k].toFixed(6)).join();
    if (!seen.has(key)) seen.set(key, i);
    weld[i] = seen.get(key)!;
  }
  return weld;
}
/** Moves the first mesh with the right number of points; normals follow the change of shape. */
export function pose(root: T.Object3D, count: number, delta?: Float32Array) {
  let done = false;
  root.traverse((o) => {
    if (done || !(o instanceof T.Mesh)) return;
    const g: T.BufferGeometry = o.geometry,
      a = g.getAttribute("position");
    if (a.count !== count || !g.index) return;
    done = true;
    if (!delta) return;
    const weld = welded(a.array),
      before = smooth(a.array, g.index.array, weld);
    for (let i = 0; i < delta.length; i++) a.array[i] += delta[i];
    const after = smooth(a.array, g.index.array, weld),
      n = g.getAttribute("normal"),
      v = new T.Vector3();
    if (n)
      for (let i = 0; i < n.count; i++)
        v.set(
          n.array[i * 3] + after[i * 3] - before[i * 3],
          n.array[i * 3 + 1] + after[i * 3 + 1] - before[i * 3 + 1],
          n.array[i * 3 + 2] + after[i * 3 + 2] - before[i * 3 + 2],
        )
          .normalize()
          .toArray(n.array, i * 3);
    a.needsUpdate = true;
    if (n) n.needsUpdate = true;
    g.computeBoundingSphere();
  });
  return done;
}

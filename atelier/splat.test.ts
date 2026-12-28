// node --test splat.test.ts : l'étirement par axe donne la même ellipse que le calcul direct
import assert from "node:assert/strict";
import { test } from "node:test";
import { Euler, MathUtils, Matrix3, Matrix4, Quaternion } from "three";
import { bake } from "./src/splat.ts";

const N = 400;
function sample() {
  const b = new ArrayBuffer(N * 32),
    f = new Float32Array(b),
    u = new Uint8Array(b);
  for (let i = 0; i < N; i++) {
    const q = new Quaternion().random();
    f.set(
      [Math.random() - 0.5, Math.random() - 0.5, Math.random() - 0.5],
      i * 8,
    );
    f.set([0.004, 0.0015, 0.0002 + 0.001 * Math.random()], i * 8 + 3);
    u.set([10, 120, 250, 200], i * 32 + 24);
    u.set(
      [q.w, q.x, q.y, q.z].map((v) => Math.min(255, Math.round(v * 128 + 128))),
      i * 32 + 28,
    );
  }
  return b;
}
function covariance(b: ArrayBuffer, i: number) {
  const f = new Float32Array(b, i * 32, 6),
    u = new Uint8Array(b, i * 32 + 28, 4);
  const [w, x, y, z] = [...u].map((v) => (v - 128) / 128);
  const r = new Matrix3().setFromMatrix4(
    new Matrix4().makeRotationFromQuaternion(
      new Quaternion(x, y, z, w).normalize(),
    ),
  );
  const s = new Matrix3().set(
    f[3] ** 2,
    0,
    0,
    0,
    f[4] ** 2,
    0,
    0,
    0,
    f[5] ** 2,
  );
  return r.clone().multiply(s).multiply(r.clone().transpose());
}
for (const pose of [
  [0, 0, 0, 0, 0, 0, 1, 1, 1],
  [0.1, -0.2, 0.3, 20, -35, 70, 1.5, 1.5, 1.5],
  [0, 0.05, 0, 10, 40, -120, 1.8, 0.6, 1.1],
])
  test("pose " + pose, () => {
    const source = sample(),
      copy = source.slice(0),
      out = bake(source, pose);
    assert.deepEqual(new Uint8Array(source), new Uint8Array(copy)); // la base ne change pas
    const [x, y, z] = pose.slice(3, 6).map(MathUtils.degToRad);
    const m = new Matrix3().setFromMatrix4(
      new Matrix4()
        .makeRotationFromEuler(new Euler(x, y, z, "ZYX"))
        .multiply(new Matrix4().makeScale(pose[6], pose[7], pose[8])),
    );
    for (let i = 0; i < N; i++) {
      const p = new Float32Array(source, i * 32, 3),
        q = new Float32Array(out, i * 32, 3),
        e = m.elements;
      for (let r = 0; r < 3; r++)
        assert.ok(
          Math.abs(
            e[r] * p[0] + e[3 + r] * p[1] + e[6 + r] * p[2] + pose[r] - q[r],
          ) < 1e-6,
        );
      const want = m
          .clone()
          .multiply(covariance(source, i))
          .multiply(m.clone().transpose()).elements,
        got = covariance(out, i).elements,
        size = Math.hypot(...want);
      assert.ok(Math.hypot(...want.map((v, j) => v - got[j])) / size < 0.03); // rotation sur 8 bits
      assert.deepEqual(
        new Uint8Array(out, i * 32 + 24, 4),
        new Uint8Array(source, i * 32 + 24, 4),
      );
    }
  });
test("fichier coupé refusé", () => {
  assert.throws(() => bake(new ArrayBuffer(33), [0, 0, 0, 0, 0, 0, 1, 1, 1]));
});

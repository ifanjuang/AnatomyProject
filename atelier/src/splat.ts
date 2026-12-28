import { Euler, MathUtils, Matrix4 } from "three";
import { active, bend, local, type Warp } from "./warp.ts";

/** Rotation et étirement de la vue, en 3 × 3 par lignes. */
function linear(pose: number[]) {
  const [x, y, z] = pose.slice(3, 6).map(MathUtils.degToRad);
  const e = new Matrix4().makeRotationFromEuler(
    new Euler(x, y, z, "ZYX"),
  ).elements;
  return [0, 1, 2].map((r) => [0, 1, 2].map((c) => e[c * 4 + r] * pose[6 + c]));
}
/** Fichier .splat (32 octets par point) transformé, même avec un étirement différent par axe. */
export function bake(
  source: ArrayBuffer,
  pose: number[],
  warp?: Warp,
): ArrayBuffer {
  if (!source.byteLength || source.byteLength % 32)
    throw Error("Fichier splat incomplet");
  const out = source.slice(0),
    f = new Float32Array(out),
    u = new Uint8Array(out),
    whole = linear(pose),
    curved = active(warp) ? warp : undefined;
  let m = whole;
  const a = new Float64Array(9), // axes du point, transformés
    c = new Float64Array(9), // covariance
    v = new Float64Array(9); // axes propres, en colonnes
  for (let i = 0, k = 0; k < f.length; i += 32, k += 8) {
    let px = f[k],
      py = f[k + 1],
      pz = f[k + 2];
    if (curved) {
      const at = [px, py, pz],
        j = local(at, curved);
      [px, py, pz] = bend(at, curved);
      m = whole.map((r) =>
        [0, 1, 2].map((c) => r[0] * j[c] + r[1] * j[3 + c] + r[2] * j[6 + c]),
      );
    }
    let w = (u[i + 28] - 128) / 128,
      x = (u[i + 29] - 128) / 128,
      y = (u[i + 30] - 128) / 128,
      z = (u[i + 31] - 128) / 128;
    const n = Math.hypot(w, x, y, z) || 1;
    ((w /= n), (x /= n), (y /= n), (z /= n));
    if (n === 1 && !w && !x && !y && !z) w = 1;
    const s0 = f[k + 3],
      s1 = f[k + 4],
      s2 = f[k + 5];
    const r00 = (1 - 2 * (y * y + z * z)) * s0,
      r01 = 2 * (x * y - w * z) * s1,
      r02 = 2 * (x * z + w * y) * s2,
      r10 = 2 * (x * y + w * z) * s0,
      r11 = (1 - 2 * (x * x + z * z)) * s1,
      r12 = 2 * (y * z - w * x) * s2,
      r20 = 2 * (x * z - w * y) * s0,
      r21 = 2 * (y * z + w * x) * s1,
      r22 = (1 - 2 * (x * x + y * y)) * s2;
    for (let r = 0; r < 3; r++) {
      const q = m[r],
        l = whole[r];
      f[k + r] = l[0] * px + l[1] * py + l[2] * pz + pose[r];
      a[r * 3] = q[0] * r00 + q[1] * r10 + q[2] * r20;
      a[r * 3 + 1] = q[0] * r01 + q[1] * r11 + q[2] * r21;
      a[r * 3 + 2] = q[0] * r02 + q[1] * r12 + q[2] * r22;
    }
    for (let r = 0; r < 3; r++)
      for (let t = 0; t < 3; t++) {
        c[r * 3 + t] =
          a[r * 3] * a[t * 3] +
          a[r * 3 + 1] * a[t * 3 + 1] +
          a[r * 3 + 2] * a[t * 3 + 2];
        v[r * 3 + t] = r === t ? 1 : 0;
      }
    // axes principaux de l'ellipsoïde transformé (Jacobi)
    for (let turn = 0; turn < 8; turn++) {
      const off = c[1] * c[1] + c[2] * c[2] + c[5] * c[5];
      if (off <= 1e-24 * (c[0] * c[0] + c[4] * c[4] + c[8] * c[8])) break;
      for (let p = 0; p < 2; p++)
        for (let q = p + 1; q < 3; q++) {
          const h = c[p * 3 + q];
          if (!h) continue;
          const g = (c[q * 4] - c[p * 4]) / (2 * h),
            t = (g < 0 ? -1 : 1) / (Math.abs(g) + Math.sqrt(g * g + 1)),
            co = 1 / Math.sqrt(t * t + 1),
            si = t * co;
          for (let j = 0; j < 3; j++) {
            const d = c[j * 3 + p],
              e = c[j * 3 + q];
            c[j * 3 + p] = co * d - si * e;
            c[j * 3 + q] = si * d + co * e;
          }
          for (let j = 0; j < 3; j++) {
            const d = c[p * 3 + j],
              e = c[q * 3 + j];
            c[p * 3 + j] = co * d - si * e;
            c[q * 3 + j] = si * d + co * e;
            const b = v[j * 3 + p],
              l = v[j * 3 + q];
            v[j * 3 + p] = co * b - si * l;
            v[j * 3 + q] = si * b + co * l;
          }
        }
    }
    for (let r = 0; r < 3; r++) f[k + 3 + r] = Math.sqrt(Math.max(c[r * 4], 0));
    // axes directs, puis quaternion (les rotations de Jacobi gardent l'orientation)
    const trace = v[0] + v[4] + v[8];
    if (trace > 0) {
      w = 1 + trace;
      x = v[7] - v[5];
      y = v[2] - v[6];
      z = v[3] - v[1];
    } else if (v[0] > v[4] && v[0] > v[8]) {
      w = v[7] - v[5];
      x = 1 + v[0] - v[4] - v[8];
      y = v[1] + v[3];
      z = v[2] + v[6];
    } else if (v[4] > v[8]) {
      w = v[2] - v[6];
      x = v[1] + v[3];
      y = 1 - v[0] + v[4] - v[8];
      z = v[5] + v[7];
    } else {
      w = v[3] - v[1];
      x = v[2] + v[6];
      y = v[5] + v[7];
      z = 1 - v[0] - v[4] + v[8];
    }
    const l = Math.hypot(w, x, y, z);
    [w, x, y, z].forEach((q, j) => {
      u[i + 28 + j] = Math.min(255, Math.round((q / l) * 128 + 128));
    });
  }
  return out;
}

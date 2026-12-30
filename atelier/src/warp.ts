/** Déformations du visage autour de son axe : menton-front en vertical, pupilles en horizontal, centre entre les pupilles. */
export type Axis = {
  centre: number[];
  x: number[];
  y: number[];
  z: number[];
  /** Distance menton-front, dans l'unité du fichier. */
  hauteur: number;
  /** Visage non reconnu : axe pris au centre de l'objet. */
  approche?: boolean;
};
export type Warp = { axis: Axis; values: number[] };
export const flat = [0, 0, 0, 0, 0, 0, 0, 0];
export const active = (w?: Warp) => !!w && w.values.some((v) => v !== 0);
const rad = Math.PI / 180;

/** Courbe l'axe vertical en arc de cercle ; au-delà de 1,5 visage, la suite reste droite. */
function arc(side: number, y: number, angle: number, height: number) {
  if (Math.abs(angle) < 1e-6) return [side, y];
  const k = angle / height,
    on = Math.min(Math.max(y, -1.5 * height), 1.5 * height),
    a = k * on,
    s = Math.sin(a),
    c = Math.cos(a);
  return [
    (1 - c) / k + side * c + (y - on) * s,
    s / k - side * s + (y - on) * c,
  ];
}
/** Point du fichier → point déformé. Ordre : trapèze, cisaillement, torsion, courbure. */
export function bend(p: ArrayLike<number>, { axis, values }: Warp) {
  const { centre: o, hauteur: H } = axis,
    d = [p[0] - o[0], p[1] - o[1], p[2] - o[2]],
    on = (v: number[]) => d[0] * v[0] + d[1] * v[1] + d[2] * v[2],
    y0 = on(axis.y),
    t = Math.min(Math.max((2 * y0) / H, -1.5), 1.5),
    x0 = on(axis.x) * Math.max(0.2, 1 + values[0] * t),
    z0 = on(axis.z) * Math.max(0.2, 1 + values[1] * t);
  let x = x0 + Math.tan(values[2] * rad) * y0,
    z = z0 + Math.tan(values[3] * rad) * y0,
    y = y0 + Math.tan(values[4] * rad) * x0;
  // torsion : l'angle va du menton au front, nul à la ligne des yeux ; absente des réglages anciens
  const turn = ((values[7] ?? 0) * rad * t) / 2;
  [x, z] = [
    x * Math.cos(turn) + z * Math.sin(turn),
    z * Math.cos(turn) - x * Math.sin(turn),
  ];
  [x, y] = arc(x, y, values[5] * rad, H);
  [z, y] = arc(z, y, values[6] * rad, H);
  return [0, 1, 2].map(
    (i) => o[i] + x * axis.x[i] + y * axis.y[i] + z * axis.z[i],
  );
}
/** Étirement local en 3 × 3 par lignes : ce que devient un petit volume autour du point. */
export function local(p: ArrayLike<number>, w: Warp) {
  const e = w.axis.hauteur * 1e-4,
    m = new Array<number>(9);
  for (let c = 0; c < 3; c++) {
    const a = [p[0], p[1], p[2]],
      b = [p[0], p[1], p[2]];
    a[c] += e;
    b[c] -= e;
    const f = bend(a, w),
      g = bend(b, w);
    for (let r = 0; r < 3; r++) m[r * 3 + c] = (f[r] - g[r]) / (2 * e);
  }
  return m;
}
/** Même calcul sur la carte graphique, pour voir des millions de splats bouger en direct. */
export const glsl = `
vec2 warpArc(vec2 p, float angle, float height) {
  if (abs(angle) < 1e-5) return p;
  float k = angle / height, on = clamp(p.y, -1.5 * height, 1.5 * height), a = k * on, s = sin(a), c = cos(a);
  return vec2((1.0 - c) / k + p.x * c + (p.y - on) * s, s / k - p.x * s + (p.y - on) * c);
}
vec3 warpFace(vec3 q, float H, vec4 a, vec4 b) {
  float t = clamp(2.0 * q.y / H, -1.5, 1.5);
  vec3 s = vec3(q.x * max(0.2, 1.0 + a.x * t), q.y, q.z * max(0.2, 1.0 + a.y * t));
  vec3 v = vec3(s.x + a.z * s.y, s.y + b.x * s.x, s.z + a.w * s.y);
  float turn = b.w * t * 0.5, tc = cos(turn), ts = sin(turn);
  v.xz = vec2(v.x * tc + v.z * ts, v.z * tc - v.x * ts);
  v.xy = warpArc(v.xy, b.y, H);
  v.zy = warpArc(v.zy, b.z, H);
  return v;
}`;
/** Réglages envoyés au calcul ci-dessus : tangentes et radians. */
export const packed = (v: number[]) => ({
  a: [v[0], v[1], Math.tan(v[2] * rad), Math.tan(v[3] * rad)],
  b: [Math.tan(v[4] * rad), v[5] * rad, v[6] * rad, (v[7] ?? 0) * rad],
});

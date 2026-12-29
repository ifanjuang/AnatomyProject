/** Réglages de coiffure : mêmes formules que tete/coiffure.py, pour que l'aperçu et l'export Unreal concordent. */
export type Hair = {
  couleur: string;
  force: number;
  saturation: number;
  clarte: number;
  epaisseur: number;
  frisottis: number;
  longueur: number;
  /** Fine hair: share of the hairs shown, in %. */
  densite?: number;
};
export const plain: Hair = {
  couleur: "#7a4a2a",
  force: 0,
  saturation: 100,
  clarte: 0,
  epaisseur: 100,
  frisottis: 0,
  longueur: 100,
};
/** Points par mèche écrits par meches3d.py. */
export const POINTS = 40;
const W = [0.2126, 0.7152, 0.0722];
const linear = (v: number) =>
  v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;

/** Nombre 0 à 1 propre à chaque mèche. */
export function random(strand: number, k: number) {
  let x = (Math.imul(strand + 1, 0x9e3779b1) + Math.imul(k, 0x85ebca6b)) >>> 0;
  x = Math.imul((x ^ (x >>> 15)) >>> 0, 0x2c1b3ced) >>> 0;
  x = Math.imul((x ^ (x >>> 12)) >>> 0, 0x297a2d39) >>> 0;
  return ((x ^ (x >>> 15)) >>> 0) / 2 ** 32;
}
/** Courbe racine → pointe des frisottis : [0, .33, .2, .67, .6, 1]. */
function curl(t: number) {
  let low = 0,
    high = 1;
  const at = (u: number, a: number, b: number, c: number, d: number) =>
    a * (1 - u) ** 3 +
    3 * b * u * (1 - u) ** 2 +
    3 * c * u * u * (1 - u) +
    d * u ** 3;
  for (let i = 0; i < 24; i++) {
    const u = (low + high) / 2;
    if (at(u, 0, 0.33, 0.67, 1) < t) low = u;
    else high = u;
  }
  return at((low + high) / 2, 0, 0.2, 0.6, 1);
}
export function comb(points: Float32Array, colors: Float32Array, r: Hair) {
  const m = POINTS,
    n = points.length / 3 / m,
    P = new Float32Array(points.length),
    C = new Float32Array(colors.length),
    target = [1, 3, 5].map((i) =>
      linear(parseInt(r.couleur.slice(i, i + 2), 16) / 255),
    ),
    middle = [0, 1, 2].map((c) => {
      const v = Float32Array.from(
        { length: colors.length / 3 },
        (_, i) => colors[i * 3 + c],
      ).sort();
      return (v[(v.length - 1) >> 1] + v[v.length >> 1]) / 2;
    }),
    lum = Math.max(
      middle[0] * W[0] + middle[1] * W[1] + middle[2] * W[2],
      1e-4,
    ),
    bright = 2 ** (r.clarte / 25),
    curls = Array.from({ length: m }, (_, j) => curl(j / (m - 1)));
  for (let i = 0; i < n; i++) {
    const o = i * m * 3;
    let length = 0;
    for (let j = 1; j < m; j++)
      length += Math.hypot(
        points[o + j * 3] - points[o + j * 3 - 3],
        points[o + j * 3 + 1] - points[o + j * 3 - 2],
        points[o + j * 3 + 2] - points[o + j * 3 - 1],
      );
    // au-delà de la pointe, la mèche continue en retombant
    const tip = [0, 1, 2].map(
      (c) => points[o + (m - 1) * 3 + c] - points[o + (m - 2) * 3 + c],
    );
    for (let pass = 0; pass < 2; pass++) {
      const l = Math.hypot(...tip) + 1e-9;
      for (let c = 0; c < 3; c++) tip[c] /= l;
      if (!pass) tip[1] -= 1;
    }
    const h = [0, 1, 2, 3].map((k) => random(i, k));
    for (let j = 0; j < m; j++) {
      const s = ((j / (m - 1)) * r.longueur) / 100,
        u = Math.min(s, 1) * (m - 1),
        k = Math.min(Math.floor(u), m - 2),
        a = u - k,
        q = o + k * 3,
        to = o + j * 3,
        mix = (from: Float32Array, c: number) =>
          from[q + c] * (1 - a) + from[q + 3 + c] * a;
      const x = s * length,
        amount =
          (r.frisottis / 100) * 0.006 * (0.2 + 1.8 * h[3] ** 2) * curls[j];
      const color = [0, 1, 2].map((c) => mix(colors, c));
      let l = color[0] * W[0] + color[1] * W[1] + color[2] * W[2];
      for (let c = 0; c < 3; c++)
        color[c] += (((target[c] * l) / lum - color[c]) * r.force) / 100;
      l = color[0] * W[0] + color[1] * W[1] + color[2] * W[2];
      for (let c = 0; c < 3; c++) {
        P[to + c] =
          mix(points, c) +
          Math.max(s - 1, 0) * length * tip[c] +
          (amount
            ? amount *
              (Math.sin(6.2832 * (x / 0.025 + h[c])) * 0.7 +
                Math.sin(6.2832 * (x / 0.009 + h[(c + 1) % 3])) * 0.3)
            : 0);
        C[to + c] =
          Math.max(l + ((color[c] - l) * r.saturation) / 100, 0) * bright;
      }
    }
  }
  return { points: P, colors: C };
}

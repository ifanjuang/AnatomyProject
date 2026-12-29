import data from "./mannequin.json" with { type: "json" };

/** Two low-poly adults, head zones and body zones. Left half only, mirrored here. Shapes: Anny (CC0 data). */
type Shape = { eye: number[]; unit: number; v: number[]; f: number[] };
type Vec = [number, number, number];
export type Figure = "woman" | "man";
export type Part = "head" | "body";
export type Face = { p: Vec[]; n: Vec; key: string };

const names: string[] = data.zones;
/** Every zone, "hf:eye:L": view, name, side of the person. */
export const ZONES = names.flatMap((z) => [z + ":L", z + ":R"]);
export const partOf = (key: string): Part => (key[0] === "h" ? "head" : "body");
export const zoneOf = (key: string) => key.split(":")[1];
/** Zones a splat head holds: head and neck; the back only when the engine makes one. */
export const zonesIn = (full: boolean) =>
  ZONES.filter(
    (k) => (k[0] === "h" || zoneOf(k) === "neck") && (full || k[1] === "f"),
  );

const built = new Map<
  Figure,
  { faces: Face[]; edges: Map<string, string[]> }
>();
const edge = (a: Vec, b: Vec) => [a.join(), b.join()].sort().join("|");
export function figure(name: Figure) {
  const kept = built.get(name);
  if (kept) return kept;
  const { v, f } = data[name] as Shape,
    faces: Face[] = [],
    edges = new Map<string, string[]>();
  for (const side of [1, -1])
    for (let i = 0; i < f.length; i += 4) {
      const at = (n: number): Vec => [
          side * v[f[i + n] * 3],
          v[f[i + n] * 3 + 1],
          v[f[i + n] * 3 + 2],
        ],
        p = side > 0 ? [at(0), at(1), at(2)] : [at(0), at(2), at(1)],
        [a, b] = [1, 2].map((n) => p[n].map((x, c) => x - p[0][c])),
        n = [
          a[1] * b[2] - a[2] * b[1],
          a[2] * b[0] - a[0] * b[2],
          a[0] * b[1] - a[1] * b[0],
        ],
        size = Math.hypot(...n) || 1,
        key = names[f[i + 3]] + (side > 0 ? ":L" : ":R");
      faces.push({ p, n: n.map((x) => x / size) as Vec, key });
      p.forEach((q, j) => {
        const id = edge(q, p[(j + 1) % 3]);
        edges.set(id, [...(edges.get(id) ?? []), key]);
      });
    }
  const made = { faces, edges };
  built.set(name, made);
  return made;
}
/** Turns the figure: yaw and pitch in degrees. */
export function turned(yaw: number, pitch = 15) {
  const a = (yaw * Math.PI) / 180,
    b = (pitch * Math.PI) / 180,
    [ca, sa, cb, sb] = [Math.cos(a), Math.sin(a), Math.cos(b), Math.sin(b)];
  return ([x, y, z]: Vec): Vec => {
    const X = x * ca + z * sa,
      Z = -x * sa + z * ca;
    return [X, y * cb - Z * sb, y * sb + Z * cb];
  };
}
/** Triangles facing the viewer, far ones first, with the lines between zones. */
export function drawing(
  name: Figure,
  back: boolean,
  turn: number,
  zoom: boolean,
) {
  const { faces, edges } = figure(name),
    { eye, unit } = data[name] as Shape,
    rot = turned((back ? 180 : 0) + (back ? -1 : 1) * turn),
    chin = (eye[1] - unit) * 1000;
  const list = faces
    .filter((f) => !zoom || Math.min(...f.p.map((p) => p[1])) > chin - 130)
    .map((f) => ({ f, n: rot(f.n), p: f.p.map(rot) }))
    .filter((x) => x.n[2] > 0.01)
    .sort(
      (a, b) =>
        a.p[0][2] + a.p[1][2] + a.p[2][2] - b.p[0][2] - b.p[1][2] - b.p[2][2],
    )
    .map(({ f, n, p }) => {
      const q = p.map((v) => v[0].toFixed(1) + " " + (-v[1]).toFixed(1));
      return {
        key: f.key,
        path: "M" + q.join("L") + "Z",
        /** Two flat tones, so that the volume reads without shading. */
        dark: n[2] < 0.55 || n[1] < -0.5,
        border: [0, 1, 2]
          .filter((i) =>
            edges.get(edge(f.p[i], f.p[(i + 1) % 3]))!.some((k) => k !== f.key),
          )
          .map((i) => "M" + q[i] + "L" + q[(i + 1) % 3])
          .join(""),
      };
    });
  const c = rot(
    zoom
      ? [0, eye[1] * 1000 - 5, (eye[2] - 0.085) * 1000]
      : [0, eye[1] * 540, 0],
  );
  const [w, h] = zoom ? [255, 330] : [1560, 1860];
  return { list, box: [c[0] - w / 2, -c[1] - h / 2, w, h].map(Math.round) };
}

export type Pick = { zones: string[]; focus: Part };
export const whole = (zones: string[], usable: string[], part: Part) => {
  const all = usable.filter((k) => partOf(k) === part);
  return all.length > 0 && all.every((k) => zones.includes(k));
};
/** Zones one click acts on: the whole part when it is not open yet, then one zone. */
export function target(
  now: Pick,
  key: string,
  usable: string[],
  both: boolean,
  /** Seen as one piece: the head drawn on the whole person. */
  block = false,
) {
  const part = partOf(key);
  if (block || now.focus !== part || !now.zones.length)
    return usable.filter((k) => partOf(k) === part);
  return (
    both ? [key.slice(0, -1) + "L", key.slice(0, -1) + "R"] : [key]
  ).filter((k) => usable.includes(k));
}
/** First click on a part takes all of it; the next one keeps one zone; the next ones add or remove. */
export function clicked(
  now: Pick,
  key: string,
  usable: string[],
  opts: { both: boolean; keep: boolean; block?: boolean },
): Pick {
  const part = partOf(key),
    hit = target(now, key, usable, opts.both, opts.block),
    other = now.zones.filter((k) => partOf(k) !== part);
  if (!hit.length) return now;
  if (opts.block || now.focus !== part || !now.zones.length) {
    // des zones de cette partie sont déjà choisies : on la rouvre sans les perdre
    if (now.focus !== part && now.zones.some((k) => partOf(k) === part))
      return { focus: part, zones: now.zones };
    return { focus: part, zones: [...(opts.keep ? other : []), ...hit] };
  }
  if (
    whole(now.zones, usable, part) &&
    usable.filter((k) => partOf(k) === part).length > hit.length
  )
    return { focus: part, zones: [...other, ...hit] };
  return {
    focus: part,
    zones: now.zones.includes(key)
      ? now.zones.filter((k) => !hit.includes(k))
      : [...new Set([...now.zones, ...hit])],
  };
}
/** Extra width in mm around the small zones, so that a finger can reach them. The last ones win. */
export const REACH: [zone: string, mm: number][] = [
  ["nose", 4],
  ["chin", 5],
  ["ear", 10],
  ["eye", 8],
  ["brow", 8],
  ["lips", 13],
];
const FACE = [
  "forehead",
  "brow",
  "eye",
  "nose",
  "cheekbone",
  "cheek",
  "lips",
  "chin",
  "jaw",
];
const SETS: Record<string, (k: string) => boolean> = {
  "Whole head": (k) => k[0] === "h",
  Neck: (k) => zoneOf(k) === "neck",
  Face: (k) => FACE.includes(zoneOf(k)),
  Eyes: (k) => ["eye", "brow"].includes(zoneOf(k)),
  Lips: (k) => zoneOf(k) === "lips",
  Hair: (k) => ["hair", "crown", "back of head", "nape"].includes(zoneOf(k)),
  "Left half": (k) => k.endsWith("L"),
  "Right half": (k) => k.endsWith("R"),
  "Front half": (k) => k[1] === "f",
  "Back half": (k) => k[1] === "b",
};
export const shortcuts = Object.keys(SETS);
export const shortcut = (name: string, usable: string[]) =>
  usable.filter(SETS[name]);
/** Short text for a selection. */
export function wording(zones: string[], usable: string[]) {
  if (!zones.length) return "no zone yet";
  const head = whole(zones, usable, "head"),
    neck = zones.some((k) => partOf(k) === "body");
  if (head) return "whole head" + (neck ? " and neck" : "");
  const list = [...new Set(zones.map(zoneOf))],
    face = FACE.every((z) => list.includes(z)),
    rest = face ? list.filter((z) => !FACE.includes(z)) : list,
    shown = [...(face ? ["face"] : []), ...rest],
    sides = new Set(zones.map((k) => k.slice(-1)));
  return (
    shown.slice(0, 3).join(", ") +
    (shown.length > 3 ? " +" + (shown.length - 3) : "") +
    (sides.size === 1
      ? " · person's " + (sides.has("L") ? "left" : "right")
      : "")
  );
}
/** Topmost layer that is on and owns the zone. */
export const owner = <T extends { on: boolean; zones: string[] }>(
  layers: T[],
  key: string,
) => layers.find((l) => l.on && l.zones.includes(key));

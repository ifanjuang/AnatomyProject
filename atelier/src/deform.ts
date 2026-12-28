import * as T from "three";
import type { SplatMesh } from "@sparkjsdev/spark";
import { active, bend, glsl, local, packed, type Warp } from "./warp";

/** Points d'origine d'une géométrie déformée, et l'attribut écrit : s'il a changé depuis, un fix l'a refait. */
type Kept = {
  attribute: T.BufferAttribute;
  version: number;
  position: Float32Array;
  normal?: Float32Array;
};
const kept = new WeakMap<T.BufferGeometry, Kept>();
const fresh = (g: T.BufferGeometry) => {
  const k = kept.get(g),
    a = g.getAttribute("position");
  return k && k.attribute === a && k.version === a.version ? k : undefined;
};
/** Remet les points d'origine, avant qu'un autre calcul ne les relise. */
export function flatten(g: T.BufferGeometry) {
  const k = fresh(g);
  if (!k) return;
  k.attribute.array.set(k.position);
  k.attribute.needsUpdate = true;
  const n = g.getAttribute("normal");
  if (n && k.normal) {
    n.array.set(k.normal);
    n.needsUpdate = true;
  }
  kept.delete(g);
}
/** Déforme les points affichés, dans le repère du fichier. */
export function deform(root: T.Object3D, warp?: Warp) {
  root.updateWorldMatrix(true, true);
  const inverse = root.matrixWorld.clone().invert(),
    done = new Set<T.BufferGeometry>();
  root.traverse((o) => {
    if (
      !(
        o instanceof T.Mesh ||
        o instanceof T.LineSegments ||
        o instanceof T.Points
      ) ||
      done.has(o.geometry)
    )
      return;
    const g: T.BufferGeometry = o.geometry;
    done.add(g);
    const before = fresh(g);
    if (!active(warp)) {
      if (before) {
        flatten(g);
        g.computeBoundingSphere();
      }
      return;
    }
    const a = g.getAttribute("position") as T.BufferAttribute,
      n = g.getAttribute("normal") as T.BufferAttribute | undefined,
      from = before?.position ?? new Float32Array(a.array),
      turned = before ? before.normal : n && new Float32Array(n.array),
      into = inverse.clone().multiply(o.matrixWorld),
      out = into.clone().invert(),
      straight = new T.Matrix3().setFromMatrix4(into),
      back = new T.Matrix3().setFromMatrix4(out),
      p = new T.Vector3(),
      m = new T.Matrix3();
    for (let i = 0; i < a.count; i++) {
      p.fromArray(from, i * 3).applyMatrix4(into);
      const at = p.toArray();
      p.fromArray(bend(at, warp!))
        .applyMatrix4(out)
        .toArray(a.array, i * 3);
      if (!n || !turned) continue;
      m.set(...(local(at, warp!) as Parameters<T.Matrix3["set"]>))
        .multiply(straight)
        .premultiply(back);
      // sur un cheveu, la « normale » est la direction de la mèche
      if (!(o instanceof T.LineSegments)) m.invert().transpose();
      p.fromArray(turned, i * 3)
        .applyMatrix3(m)
        .normalize()
        .toArray(n.array, i * 3);
    }
    a.needsUpdate = true;
    if (n) n.needsUpdate = true;
    kept.set(g, {
      attribute: a,
      version: a.version,
      position: from,
      normal: turned,
    });
    g.computeBoundingSphere();
  });
}
type Dyno = (typeof import("@sparkjsdev/spark"))["dyno"];
/** Branche la déformation sur des splats ; renvoie la fonction qui la règle. */
export function curve(gs: SplatMesh, d: Dyno) {
  const on = d.dynoFloat(0),
    height = d.dynoFloat(1),
    centre = d.dynoVec3(new T.Vector3()),
    axes = d.dynoMat3(new T.Matrix3()),
    a = d.dynoVec4(new T.Vector4()),
    b = d.dynoVec3(new T.Vector3());
  gs.covObjectModifiers = [
    d.dynoBlock(
      { covsplat: d.CovSplat },
      { covsplat: d.CovSplat },
      ({ covsplat }) =>
        d.dyno({
          inTypes: {
            covsplat: d.CovSplat,
            on: "float",
            height: "float",
            centre: "vec3",
            axes: "mat3",
            a: "vec4",
            b: "vec3",
          },
          outTypes: { covsplat: d.CovSplat },
          inputs: { covsplat, on, height, centre, axes, a, b },
          globals: () => [glsl],
          statements: ({ inputs: i, outputs: { covsplat: o } }) =>
            `${o} = ${i.covsplat};
if (${i.on} > 0.5) {
  vec3 q = (${o}.center - ${i.centre}) * ${i.axes};
  vec3 w = warpFace(q, ${i.height}, ${i.a}, ${i.b});
  float e = ${i.height} * 0.005;
  mat3 j;
  j[0] = warpFace(q + vec3(e, 0.0, 0.0), ${i.height}, ${i.a}, ${i.b}) - warpFace(q - vec3(e, 0.0, 0.0), ${i.height}, ${i.a}, ${i.b});
  j[1] = warpFace(q + vec3(0.0, e, 0.0), ${i.height}, ${i.a}, ${i.b}) - warpFace(q - vec3(0.0, e, 0.0), ${i.height}, ${i.a}, ${i.b});
  j[2] = warpFace(q + vec3(0.0, 0.0, e), ${i.height}, ${i.a}, ${i.b}) - warpFace(q - vec3(0.0, 0.0, e), ${i.height}, ${i.a}, ${i.b});
  j = ${i.axes} * (j / (2.0 * e)) * transpose(${i.axes});
  vec3 s = ${o}.xxyyzz, t = ${o}.xyxzyz;
  mat3 c = j * mat3(s.x, t.x, t.y, t.x, s.y, t.z, t.y, t.z, s.z) * transpose(j);
  ${o}.center = ${i.centre} + ${i.axes} * w;
  ${o}.xxyyzz = vec3(c[0][0], c[1][1], c[2][2]);
  ${o}.xyxzyz = vec3(c[1][0], c[2][0], c[2][1]);
}`.split("\n"),
        }).outputs,
    ),
  ];
  gs.updateGenerator();
  return (warp?: Warp) => {
    on.value = active(warp) ? 1 : 0;
    if (warp) {
      const { axis, values } = warp,
        p = packed(values);
      height.value = axis.hauteur;
      centre.value.fromArray(axis.centre);
      axes.value.fromArray([...axis.x, ...axis.y, ...axis.z]); // en colonnes
      a.value.fromArray(p.a);
      b.value.fromArray(p.b);
    }
    gs.updateVersion();
  };
}
/** Repère visible du pivot : menton-front en vert, ligne des pupilles en rouge. */
export function guide({ axis: { centre, x, y, hauteur } }: Warp) {
  const at = (v: number[], k: number) => centre.map((c, i) => c + v[i] * k),
    lines = new T.LineSegments(
      new T.BufferGeometry()
        .setAttribute(
          "position",
          new T.Float32BufferAttribute(
            [
              ...at(y, -hauteur),
              ...at(y, 0.6 * hauteur),
              ...at(x, -0.5 * hauteur),
              ...at(x, 0.5 * hauteur),
            ],
            3,
          ),
        )
        .setAttribute(
          "color",
          new T.Float32BufferAttribute(
            [0.4, 0.95, 0.7, 0.4, 0.95, 0.7, 1, 0.45, 0.45, 1, 0.45, 0.45],
            3,
          ),
        ),
      new T.LineBasicMaterial({
        vertexColors: true,
        depthTest: false,
        transparent: true,
      }),
    );
  lines.renderOrder = 1000;
  return lines;
}

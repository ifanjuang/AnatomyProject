import { useEffect, useRef, useState } from "react";
import * as T from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { Stack } from "./mods";
import { moves, pose, type Shapes } from "./face";
import { comb, POINTS, type Hair } from "./hair";
import { curve, deform, flatten, guide } from "./deform";
import type { Warp } from "./warp";
import { PLYLoader } from "three/addons/loaders/PLYLoader.js";

type Layer = {
  url: string;
  kind: string;
  pose: number[];
  /** Déformation autour de l’axe du visage, appliquée avant la pose. */
  warp?: Warp;
  /** Montre le pivot pendant le réglage. */
  pivot?: boolean;
  maps: { role: string; url: string }[];
  parts?: string[];
  /** Fix actifs : différence avec la base, et pièces ajoutées (cils…). */
  mods?: {
    /** Tête corrigée, comparée à la base ; absente si le fix n'est qu'une pièce. */
    url?: string;
    force: number;
    cover: boolean;
    parts: string[];
    hair?: Hair;
    /** Fine hair: density and thickness show here. */
    fine?: boolean;
    /** Expressions, applied after the fixes. */
    face?: {
      list: string;
      data: string;
      mouth: string;
      weights: Record<string, number>;
    };
  }[];
};
function transform(o: T.Object3D, p: number[]) {
  o.position.fromArray(p);
  o.rotation.set(
    ...(p.slice(3, 6).map(T.MathUtils.degToRad) as [number, number, number]),
    "ZYX",
  );
  o.scale.fromArray(p, 6);
  o.updateMatrixWorld();
}
/** Reflet le long des mèches : la normale du fichier est la direction du cheveu. */
function shine(o: T.LineSegments) {
  const m = o.material as T.LineBasicMaterial;
  m.onBeforeCompile = (s) => {
    s.vertexShader =
      "varying vec3 vHair; varying float vStrand;\n" +
      s.vertexShader.replace(
        "#include <begin_vertex>",
        "#include <begin_vertex>\nvHair = normalMatrix * normal; vStrand = fract(sin(float(gl_VertexID / 40) * 12.9898) * 43758.5453);",
      );
    s.fragmentShader =
      "varying vec3 vHair; varying float vStrand;\n" +
      s.fragmentShader.replace(
        "#include <color_fragment>",
        `#include <color_fragment>
        float hairDot = dot(normalize(vHair), normalize(vec3(0.3, 0.6, 0.75)));
        float hairSin = sqrt(max(0.0, 1.0 - hairDot * hairDot));
        diffuseColor.rgb = diffuseColor.rgb * (0.35 + 1.1 * hairSin) * (0.75 + 0.5 * vStrand)
          + 0.10 * pow(hairSin, 60.0) * (0.4 + diffuseColor.rgb);`,
      );
  };
}
/** Mèches d'origine, relues à chaque réglage pour ne rien cumuler. */
const raw = new WeakMap<
  T.BufferGeometry,
  { points: Float32Array; colors: Float32Array }
>();
function groom(root: T.Object3D, hair: Hair, fine = false) {
  root.traverse((o) => {
    if (!(o instanceof T.LineSegments)) return;
    const g: T.BufferGeometry = o.geometry;
    flatten(g);
    if (!raw.has(g)) {
      const c = g.getAttribute("color"),
        colors = new Float32Array(c.count * 3);
      for (let i = 0; i < c.count; i++) {
        colors[i * 3] = c.getX(i);
        colors[i * 3 + 1] = c.getY(i);
        colors[i * 3 + 2] = c.getZ(i);
      }
      raw.set(g, {
        points: (g.getAttribute("position").array as Float32Array).slice(),
        colors,
      });
      shine(o);
    }
    const from = raw.get(g)!,
      made = comb(from.points, from.colors, hair);
    g.setAttribute("position", new T.BufferAttribute(made.points, 3));
    g.setAttribute("color", new T.BufferAttribute(made.colors, 3));
    if (fine) {
      const strands = made.points.length / 3 / POINTS,
        each = (g.index?.count ?? made.points.length / 3) / strands,
        m = o.material as T.LineBasicMaterial;
      g.setDrawRange(
        0,
        Math.round((strands * (hair.densite ?? 100)) / 100) * each,
      );
      m.transparent = true;
      m.depthWrite = false;
      m.opacity = Math.min(1, (0.35 * hair.epaisseur) / 100);
    }
    g.computeBoundingSphere();
  });
}
async function materials(root: T.Object3D, maps: Layer["maps"]) {
  const roles: Record<string, string> = {
    albedo: "map",
    normal: "normalMap",
    roughness: "roughnessMap",
  };
  for (const map of maps) {
    const slot = roles[map.role];
    if (!Object.hasOwn(roles, map.role)) continue;
    const texture = await new T.TextureLoader().loadAsync(map.url);
    texture.flipY = false;
    if (slot === "map") texture.colorSpace = T.SRGBColorSpace;
    root.traverse((o) => {
      if (o instanceof T.Mesh)
        for (const m of [o.material].flat()) {
          if (slot in m) {
            m[slot]?.dispose();
            m[slot] = texture;
            m.needsUpdate = true;
          }
        }
    });
  }
}
/** Des centaines de splats presque transparents s’additionnent : sur 8 bits, les arrondis virent au vert et au rose. */
function precise(renderer: T.WebGLRenderer) {
  const gl = renderer.getContext() as WebGL2RenderingContext & {
    drawingBufferStorage?(f: number, w: number, h: number): void;
  };
  if (!gl.drawingBufferStorage) return; // navigateur ancien
  if (!gl.getExtension("EXT_color_buffer_float")) return;
  gl.drawingBufferStorage(
    gl.RGBA16F,
    gl.drawingBufferWidth,
    gl.drawingBufferHeight,
  );
}
export const modes = ["Textured", "Clay", "Wireframe", "Normals"];
export type Stats = {
  vertices: number;
  triangles: number;
  flat: number;
  open: number;
  uv: boolean;
  size: number[];
};
function look(scene: T.Scene, mode: string) {
  scene.overrideMaterial?.dispose();
  scene.overrideMaterial =
    mode === "Clay"
      ? new T.MeshStandardMaterial({ color: 0xb8b2aa, roughness: 0.85 })
      : mode === "Wireframe"
        ? new T.MeshBasicMaterial({ color: 0x78e1c4, wireframe: true })
        : mode === "Normals"
          ? new T.MeshNormalMaterial()
          : null;
}
/** Contrôle du maillage. Les sommets de même position sont confondus (coutures UV). */
export function inspect(root: T.Object3D): Stats {
  const out = { vertices: 0, triangles: 0, flat: 0, open: 0, uv: true };
  const size = new T.Box3().setFromObject(root).getSize(new T.Vector3());
  const step = Math.max(size.length(), 1e-9) * 1e-7;
  root.traverse((o) => {
    if (!(o instanceof T.Mesh)) return;
    const p = o.geometry.getAttribute("position"),
      index = o.geometry.index,
      n = index ? index.count : p.count;
    out.vertices += p.count;
    out.triangles += n / 3;
    out.uv &&= o.geometry.hasAttribute("uv");
    const ids = new Map<string, number>(),
      weld = new Uint32Array(p.count),
      edges = new Map<number, number>();
    for (let i = 0; i < p.count; i++) {
      const key = [p.getX(i), p.getY(i), p.getZ(i)]
        .map((v) => Math.round(v / step))
        .join();
      if (!ids.has(key)) ids.set(key, ids.size);
      weld[i] = ids.get(key)!;
    }
    for (let i = 0; i < n; i += 3) {
      const t = [0, 1, 2].map((k) => weld[index ? index.getX(i + k) : i + k]);
      if (new Set(t).size < 3) {
        out.flat++;
        continue;
      }
      for (let k = 0; k < 3; k++) {
        const a = t[k],
          b = t[(k + 1) % 3],
          e = Math.min(a, b) * ids.size + Math.max(a, b);
        edges.set(e, (edges.get(e) ?? 0) + 1);
      }
    }
    for (const count of edges.values()) if (count === 1) out.open++;
  });
  return { ...out, size: size.toArray() };
}
export function Viewer({
  layers,
  mode = modes[0],
  measured,
  baker,
}: {
  layers: Layer[];
  mode?: string;
  measured?: (stats: Stats | undefined) => void;
  /** Donne le maillage affiché, fix actifs compris, en un seul GLB. */
  baker?: React.RefObject<(() => Promise<ArrayBuffer>) | null>;
}) {
  const host = useRef<HTMLDivElement>(null);
  const stage = useRef<T.Scene>(null),
    wanted = useRef(mode);
  wanted.current = mode;
  useEffect(() => {
    if (stage.current) look(stage.current, mode);
  }, [mode]);
  const [error, setError] = useState(""),
    [loading, load] = useState(true);
  // les poses changent en direct, sans recharger les fichiers
  const placed = useRef<T.Object3D[]>([]),
    poses = useRef<number[][]>([]);
  poses.current = layers.map((l) => l.pose);
  const placing = JSON.stringify(poses.current);
  useEffect(() => {
    placed.current.forEach((o, i) => transform(o, poses.current[i]));
  }, [placing]);
  const warps = useRef<Layer["warp"][]>([]),
    pivots = useRef<(boolean | undefined)[]>([]),
    curves = useRef<((w?: Warp) => void)[]>([]),
    guides = useRef<T.LineSegments[]>([]);
  warps.current = layers.map((l) => l.warp);
  pivots.current = layers.map((l) => l.pivot);
  function reshape(i: number) {
    const warp = warps.current[i],
      root = placed.current[i];
    curves.current[i]?.(warp);
    const old = guides.current[i];
    if (old) {
      old.removeFromParent();
      old.geometry.dispose();
      (old.material as T.Material).dispose();
      delete guides.current[i];
    }
    if (root && warp && pivots.current[i])
      root.add((guides.current[i] = guide(warp)));
  }
  const curving = JSON.stringify([warps.current, pivots.current]);
  useEffect(() => {
    // un pas de curseur par image, les maillages étant recalculés point par point
    const frame = requestAnimationFrame(() =>
      placed.current.forEach((_, i) => reshape(i)),
    );
    return () => cancelAnimationFrame(frame);
  }, [curving]);
  const mods = useRef<Layer["mods"][]>([]),
    refit = useRef<(() => Promise<void>)[]>([]);
  mods.current = layers.map((l) => l.mods);
  const fitted = JSON.stringify(mods.current);
  useEffect(() => {
    // regroupe les pas du curseur de force
    const timer = window.setTimeout(
      () =>
        Promise.all(refit.current.map((run) => run?.())).catch((e) =>
          setError(String(e)),
        ),
      40,
    );
    return () => clearTimeout(timer);
  }, [fitted]);
  const key = JSON.stringify(
    layers.map((l) => ({
      ...l,
      pose: undefined,
      mods: undefined,
      warp: undefined,
      pivot: undefined,
    })),
  );
  useEffect(() => {
    const target = host.current!,
      abort = new AbortController();
    let renderer: T.WebGLRenderer;
    try {
      renderer = new T.WebGLRenderer({ alpha: true, antialias: true });
    } catch {
      setError("WebGL 2 is not available");
      return;
    }
    setError("");
    target.append(renderer.domElement);
    measured?.(undefined);
    const scene = new T.Scene(),
      camera = new T.PerspectiveCamera(45, 1, 0.001, 10000);
    stage.current = scene;
    look(scene, wanted.current);
    const controls = new OrbitControls(camera, renderer.domElement);
    scene.add(new T.HemisphereLight(0xffffff, 0x8090af, 2));
    const light = new T.DirectionalLight(0xffffff, 2);
    light.position.set(1, 2, 3);
    scene.add(light);
    const resize = new ResizeObserver(() => {
      renderer.setSize(target.clientWidth, target.clientHeight);
      camera.aspect = target.clientWidth / Math.max(1, target.clientHeight);
      camera.updateProjectionMatrix();
    });
    resize.observe(target);
    const bounds = new T.Box3();
    let spark: { dispose(): void } | undefined;
    function release(root: T.Object3D) {
      root.traverse((obj) => {
        if (
          obj instanceof T.Mesh ||
          obj instanceof T.Points ||
          obj instanceof T.Line
        ) {
          obj.geometry.dispose();
          for (const mat of [obj.material].flat()) {
            for (const value of Object.values(mat))
              if (value instanceof T.Texture) value.dispose();
            mat.dispose();
          }
        }
      });
    }
    async function start() {
      for (const [index, layer] of layers.entries()) {
        const response = await fetch(layer.url, { signal: abort.signal });
        if (!response.ok) throw Error("File unavailable");
        const data = await response.arrayBuffer();
        const tint =
          layers.length === 2 ? [0x448cff, 0xff5555][index] : undefined;
        if (layer.kind === "gs") {
          const { SparkRenderer, SplatMesh, dyno } =
            await import("@sparkjsdev/spark");
          if (abort.signal.aborted) return;
          if (!spark) {
            // covariances : un étirement par axe reste juste à l’écran
            const s = new SparkRenderer({ renderer, covSplats: true });
            precise(renderer);
            scene.add(s);
            spark = s;
          }
          const gs = new SplatMesh({
            fileBytes: data,
            fileName: "scene.splat",
            extSplats: true,
            covSplats: true,
          });
          await gs.initialized;
          if (abort.signal.aborted) {
            gs.dispose();
            return;
          }
          transform(gs, poses.current[index]);
          placed.current[index] = gs;
          curves.current[index] = curve(gs, dyno);
          reshape(index);
          scene.add(gs);
          bounds.union(gs.getBoundingBox(true).applyMatrix4(gs.matrixWorld));
          continue;
        }
        let object: T.Object3D;
        if (layer.kind === "cloud") {
          const geo = new PLYLoader().parse(data);
          object = new T.Points(
            geo,
            new T.PointsMaterial({
              color: tint ?? 0x83dfca,
              size: 2,
              sizeAttenuation: false,
              vertexColors: !tint && geo.hasAttribute("color"),
            }),
          );
        } else {
          const manager = new T.LoadingManager();
          manager.setURLModifier((url) => {
            if (!/^(blob:|data:)/.test(url))
              throw Error("A self-contained GLB is required");
            return url;
          });
          const head = (await new GLTFLoader(manager).parseAsync(data, ""))
            .scene;
          object = new T.Group().add(head);
          await materials(object, layer.maps);
          if (layer.kind === "mesh" && layers.length === 1)
            measured?.(inspect(object));
          for (const url of layer.parts ?? []) {
            const part = await fetch(url, { signal: abort.signal });
            if (!part.ok) throw Error("Part unavailable");
            object.add(
              (
                await new GLTFLoader(manager).parseAsync(
                  await part.arrayBuffer(),
                  "",
                )
              ).scene,
            );
          }
          if (layer.mods) {
            const load = async (url: string) => {
              const r = await fetch(url, { signal: abort.signal });
              if (!r.ok) throw Error("Fix unavailable");
              return (
                await new GLTFLoader(manager).parseAsync(
                  await r.arrayBuffer(),
                  "",
                )
              ).scene;
            };
            const stack = new Stack(head, load),
              extra = new Map<string, T.Object3D>(),
              body = object;
            let turn = 0,
              shapes: Promise<[Shapes, ArrayBuffer]> | undefined;
            const refresh = async () => {
              const mine = ++turn,
                wanted = mods.current[index] ?? [],
                stale = () => mine !== turn || abort.signal.aborted;
              setError("");
              await stack.apply(
                wanted
                  .filter((m) => m.url)
                  .map((m) => ({
                    url: m.url!,
                    force: m.force / 100,
                    cover: m.cover,
                  })),
                stale,
              );
              const pieces = wanted.flatMap((m) => m.parts);
              for (const url of pieces)
                if (!extra.has(url)) {
                  const part = await load(url);
                  if (stale() || extra.has(url)) return;
                  extra.set(url, part);
                  body.add(part);
                }
              const face = wanted.find((m) => m.face)?.face;
              if (face) {
                shapes ??= Promise.all([
                  fetch(face.list, { signal: abort.signal }).then((r) =>
                    r.json(),
                  ),
                  fetch(face.data, { signal: abort.signal }).then((r) =>
                    r.arrayBuffer(),
                  ),
                ]);
                const [about, data]: [Shapes, ArrayBuffer] = await shapes;
                if (stale()) return;
                if (
                  !pose(
                    head,
                    about.count.head,
                    moves(about, data, face.weights, "head"),
                  )
                )
                  throw Error("The expressions do not match this head");
                const mouth = extra.get(face.mouth);
                if (mouth) {
                  mouth.traverse((o) => {
                    if (!(o instanceof T.Mesh)) return;
                    const g: T.BufferGeometry = o.geometry;
                    flatten(g);
                    for (const name of ["position", "normal"]) {
                      const a = g.getAttribute(name);
                      if (!a) continue;
                      const key = "rest_" + name;
                      g.userData[key] ??= a.array.slice();
                      a.array.set(g.userData[key]);
                      a.needsUpdate = true;
                    }
                  });
                  pose(
                    mouth,
                    about.count.mouth ?? 0,
                    moves(about, data, face.weights, "mouth"),
                  );
                }
              }
              if (stale()) return;
              for (const [url, part] of extra)
                part.visible = pieces.includes(url);
              for (const m of wanted)
                if (m.hair)
                  for (const url of m.parts) {
                    const part = extra.get(url)!,
                      key = JSON.stringify(m.hair);
                    if (part.userData.hair === key) continue;
                    groom(part, m.hair, m.fine);
                    part.userData.hair = key;
                  }
            };
            const run = async () => {
              await refresh();
              deform(body, warps.current[index]);
            };
            refit.current[index] = run;
            await run();
            if (baker && layers.length === 1)
              baker.current = async () => {
                await run();
                const { GLTFExporter } =
                  await import("three/addons/exporters/GLTFExporter.js");
                return (await new GLTFExporter().parseAsync(body.children, {
                  binary: true,
                  maxTextureSize: 16384,
                })) as ArrayBuffer;
              };
          }
          if (tint)
            object.traverse((o) => {
              if (o instanceof T.Mesh)
                for (const m of [o.material].flat()) m.color?.setHex(tint);
            });
        }
        if (abort.signal.aborted) {
          release(object);
          return;
        }
        const group = new T.Group();
        group.add(object);
        transform(group, poses.current[index]);
        placed.current[index] = group;
        curves.current[index] = (w) => deform(object, w);
        reshape(index);
        scene.add(group);
        bounds.expandByObject(group);
      }
      if (bounds.isEmpty()) throw Error("Empty geometry");
      bounds.getCenter(controls.target);
      if (layers.length === 1)
        controls.target.sub(new T.Vector3().fromArray(layers[0].pose));
      const r = Math.max(bounds.getSize(new T.Vector3()).length(), 0.001);
      camera.position.copy(controls.target);
      camera.position.z += r * 1.45;
      camera.near = r / 10000;
      camera.far = r * 100;
      camera.updateProjectionMatrix();
      controls.update();
      renderer.setAnimationLoop(() => renderer.render(scene, camera));
      load(false);
    }
    load(true);
    start().catch((e) => {
      if (!abort.signal.aborted) setError(String(e));
    });
    return () => {
      abort.abort();
      stage.current = null;
      placed.current = [];
      refit.current = [];
      curves.current = [];
      guides.current = [];
      if (baker) baker.current = null;
      scene.overrideMaterial?.dispose();
      resize.disconnect();
      controls.dispose();
      renderer.setAnimationLoop(null);
      for (const obj of scene.children)
        if (
          "getBoundingBox" in obj &&
          "dispose" in obj &&
          typeof obj.dispose === "function"
        )
          obj.dispose();
      spark?.dispose();
      release(scene);
      renderer.dispose();
      renderer.forceContextLoss();
      renderer.domElement.remove();
    };
  }, [key]);
  return (
    <>
      <div className="viewer" ref={host} />
      {loading && !error && <p role="status">Loading the 3D object…</p>}
      {error && <p role="alert">{error}</p>}
    </>
  );
}

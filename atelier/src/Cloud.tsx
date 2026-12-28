import { useEffect, useRef, useState } from "react";
import * as T from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { PLYLoader } from "three/addons/loaders/PLYLoader.js";

type Layer = {
  url: string;
  kind: string;
  pose: number[];
  maps: { role: string; url: string }[];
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
export function Viewer({ layers }: { layers: Layer[] }) {
  const host = useRef<HTMLDivElement>(null);
  const [error, setError] = useState("");
  const key = JSON.stringify(layers);
  useEffect(() => {
    const target = host.current!,
      abort = new AbortController();
    let renderer: T.WebGLRenderer;
    try {
      renderer = new T.WebGLRenderer({ alpha: true, antialias: true });
    } catch {
      setError("WebGL 2 indisponible");
      return;
    }
    setError("");
    target.append(renderer.domElement);
    const scene = new T.Scene(),
      camera = new T.PerspectiveCamera(45, 1, 0.001, 10000);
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
        if (obj instanceof T.Mesh || obj instanceof T.Points) {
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
        if (!response.ok) throw Error("Fichier indisponible");
        const data = await response.arrayBuffer();
        const tint =
          layers.length === 2 ? [0x448cff, 0xff5555][index] : undefined;
        if (layer.kind === "gs") {
          const { SparkRenderer, SplatMesh } =
            await import("@sparkjsdev/spark");
          if (abort.signal.aborted) return;
          if (!spark) {
            const s = new SparkRenderer({ renderer });
            scene.add(s);
            spark = s;
          }
          const gs = new SplatMesh({
            fileBytes: data,
            fileName: "scene.splat",
          });
          await gs.initialized;
          if (abort.signal.aborted) {
            gs.dispose();
            return;
          }
          transform(gs, layer.pose);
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
            if (!/^(blob:|data:)/.test(url)) throw Error("GLB autonome requis");
            return url;
          });
          object = (await new GLTFLoader(manager).parseAsync(data, "")).scene;
          await materials(object, layer.maps);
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
        transform(group, layer.pose);
        scene.add(group);
        bounds.expandByObject(group);
      }
      if (bounds.isEmpty()) throw Error("Géométrie vide");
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
    }
    start().catch((e) => {
      if (!abort.signal.aborted) setError(String(e));
    });
    return () => {
      abort.abort();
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
      {error && <p role="alert">{error}</p>}
    </>
  );
}

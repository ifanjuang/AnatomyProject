import * as T from "three";

/** Fix calculé à part, gardé comme une différence avec la base : on l'active ou on le coupe sans recalcul. */
type Pixels = { index: Uint32Array; delta: Int16Array };
type Part = {
  position: Float32Array;
  normal?: Float32Array;
  maps: Record<string, Pixels>;
  /** Triangles kept, when the fix hides some. */
  index?: T.BufferAttribute;
};
type Base = {
  mesh: T.Mesh;
  index: T.BufferAttribute | null;
  position: Float32Array;
  normal?: Float32Array;
  maps: Record<string, { texture: T.Texture; image: ImageData }>;
};
const slots = ["map", "normalMap", "roughnessMap"];

function read(texture: T.Texture, width?: number, height?: number) {
  const source = texture.image as ImageBitmap,
    canvas = document.createElement("canvas");
  canvas.width = width ?? source.width;
  canvas.height = height ?? source.height;
  const context = canvas.getContext("2d", { willReadFrequently: true })!;
  context.drawImage(source, 0, 0, canvas.width, canvas.height);
  return context.getImageData(0, 0, canvas.width, canvas.height);
}
function meshes(root: T.Object3D) {
  const found: T.Mesh[] = [];
  root.traverse((o) => {
    if (o instanceof T.Mesh) found.push(o);
  });
  return found;
}
const material = (mesh: T.Mesh) =>
  [mesh.material].flat()[0] as unknown as Record<string, T.Texture | null>;
const floats = (mesh: T.Mesh, name: string) => {
  const a = mesh.geometry.getAttribute(name);
  return a ? new Float32Array(a.array) : undefined;
};

export function subtract(base: ArrayLike<number>, other: ArrayLike<number>) {
  const out = new Float32Array(base.length);
  for (let i = 0; i < out.length; i++) out[i] = other[i] - base[i];
  return out;
}
/** Seuls les pixels qui changent sont gardés : quelques Mo par fix au lieu de 50. */
export function changes(
  base: Uint8ClampedArray,
  other: Uint8ClampedArray,
): Pixels {
  let n = 0;
  const differ = (i: number) =>
    Math.abs(base[i] - other[i]) > 1 ||
    Math.abs(base[i + 1] - other[i + 1]) > 1 ||
    Math.abs(base[i + 2] - other[i + 2]) > 1;
  for (let i = 0; i < base.length; i += 4) if (differ(i)) n++;
  const index = new Uint32Array(n),
    delta = new Int16Array(n * 3);
  for (let i = 0, k = 0; i < base.length; i += 4)
    if (differ(i)) {
      index[k] = i;
      for (let c = 0; c < 3; c++) delta[k * 3 + c] = other[i + c] - base[i + c];
      k++;
    }
  return { index, delta };
}
type Paint = Pixels & {
  force?: number;
  /** Remplissage des zones vides : il recouvre, il ne s'additionne pas. */
  cover?: boolean;
};
/** Calques de bas en haut : un réglage s'ajoute, un remplissage recouvre ; l'arrondi à 0-255 se fait une seule fois, à la fin. */
export function blend(base: Uint8ClampedArray, layers: Paint[]) {
  const sum = new Int16Array(base),
    filled = new Uint8Array(base.length / 4),
    holes = layers.some((l) => l.cover && l.force !== 0);
  for (const { index, delta, force = 1, cover } of layers)
    for (let k = 0; k < index.length; k++) {
      const i = index[k];
      if (cover) {
        // recouvre ce qui est dessous ; un fix placé au-dessus s'ajoute encore
        if (!force) continue;
        filled[i / 4] = 1;
        for (let c = 0; c < 3; c++)
          sum[i + c] += Math.round(
            (base[i + c] + delta[k * 3 + c] - sum[i + c]) * Math.min(force, 1),
          );
        continue;
      }
      if (holes) {
        // les trous noirs d'un autre fix ne doivent pas revenir sur la peau remplie
        const before = base[i] + base[i + 1] + base[i + 2],
          change = delta[k * 3] + delta[k * 3 + 1] + delta[k * 3 + 2];
        if ((filled[i / 4] && before < 24) || change < -0.45 * before) continue;
      }
      for (let c = 0; c < 3; c++)
        sum[i + c] += Math.round(delta[k * 3 + c] * force);
    }
  return new Uint8ClampedArray(sum);
}

export class Stack {
  private bases: Base[];
  private load: (url: string) => Promise<T.Object3D>;
  private made: T.Texture[] = [];
  private cache = new Map<string, Promise<Part[]>>();
  constructor(root: T.Object3D, load: (url: string) => Promise<T.Object3D>) {
    this.load = load;
    this.bases = meshes(root).map((mesh) => ({
      mesh,
      index: mesh.geometry.index,
      position: floats(mesh, "position")!,
      normal: floats(mesh, "normal"),
      maps: {},
    }));
  }
  private async parts(url: string): Promise<Part[]> {
    const root = await this.load(url),
      others = meshes(root);
    if (
      others.length !== this.bases.length ||
      others.some(
        (m, i) =>
          m.geometry.getAttribute("position").array.length !==
          this.bases[i].position.length,
      )
    )
      throw Error("This fix does not have the same points as the base");
    return others.map((mesh, i) => {
      const base = this.bases[i],
        maps: Part["maps"] = {},
        normal = floats(mesh, "normal");
      for (const slot of slots) {
        const mine = material(base.mesh)[slot],
          theirs = material(mesh)[slot];
        if (!theirs || !(base.maps[slot] || mine)) continue;
        base.maps[slot] ??= { texture: mine!, image: read(mine!) };
        const { image } = base.maps[slot];
        maps[slot] = changes(
          image.data,
          read(theirs, image.width, image.height).data,
        );
        theirs.dispose();
      }
      const part = {
        position: subtract(base.position, floats(mesh, "position")!),
        normal: normal && base.normal && subtract(base.normal, normal),
        maps,
        index:
          mesh.geometry.index &&
          base.index &&
          mesh.geometry.index.count !== base.index.count
            ? mesh.geometry.index
            : undefined,
      };
      mesh.geometry.dispose();
      for (const m of [mesh.material].flat()) m.dispose();
      return part;
    });
  }
  /** Fix actifs, dans l'ordre ; une liste vide rend la base d'origine. */
  async apply(
    active: { url: string; force: number; cover?: boolean }[],
    stale: () => boolean,
  ) {
    const loaded = await Promise.all(
      active.map(({ url }) => {
        if (!this.cache.has(url)) {
          const pending = this.parts(url);
          pending.catch(() => this.cache.delete(url));
          this.cache.set(url, pending);
        }
        return this.cache.get(url)!;
      }),
    );
    if (stale()) return;
    this.made.splice(0).forEach((t) => t.dispose());
    this.bases.forEach((base, i) => {
      for (const name of ["position", "normal"] as const) {
        const from = base[name];
        if (!from) continue;
        const attribute = base.mesh.geometry.getAttribute(name),
          to = attribute.array;
        to.set(from);
        loaded.forEach((part, n) => {
          const d = part[i][name],
            force = active[n].force;
          if (d) for (let k = 0; k < d.length; k++) to[k] += d[k] * force;
        });
        attribute.needsUpdate = true;
      }
      base.mesh.geometry.setIndex(
        loaded.map((part) => part[i].index).find(Boolean) ?? base.index,
      );
      base.mesh.geometry.computeBoundingSphere();
      const m = material(base.mesh);
      for (const [slot, { texture, image }] of Object.entries(base.maps)) {
        const layers = loaded
          .map((part, n) => ({
            ...part[i].maps[slot],
            force: active[n].force,
            cover: active[n].cover,
          }))
          .filter((l) => l.index?.length && l.force);
        let next = texture;
        if (layers.length) {
          const canvas = document.createElement("canvas");
          canvas.width = image.width;
          canvas.height = image.height;
          canvas
            .getContext("2d")!
            .putImageData(
              new ImageData(
                blend(image.data, layers),
                image.width,
                image.height,
              ),
              0,
              0,
            );
          next = texture.clone();
          next.source = new T.Source(canvas);
          next.needsUpdate = true;
          this.made.push(next);
        }
        m[slot] = next;
        if (slot === "roughnessMap" && m.metalnessMap) m.metalnessMap = next;
      }
    });
  }
}

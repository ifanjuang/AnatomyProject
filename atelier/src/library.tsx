import {
  Image,
  Film,
  FlaskConical,
  ScanLine,
  Layers,
  Axis3D,
  Box,
  Orbit,
  ScatterChart,
  ChevronDown,
  ChevronRight,
  Eye,
  EyeOff,
} from "lucide-react";
import { useState } from "react";
export const icons = {
  photo: Image,
  map: Layers,
  video: Film,
  test: FlaskConical,
  analysis: ScanLine,
  depth: Layers,
  normal: Axis3D,
  mesh: Box,
  gs: Orbit,
  cloud: ScatterChart,
  data: Layers,
};
export const engines: Record<string, [string, string]> = {
  mhr: ["MHR", "#8ab8fc"],
  metahuman: ["MetaHuman", "#da95ff"],
  atelier: ["Atelier", "#899db7"],
  pillow: ["Pillow", "#bb93fa"],
  projection: ["Projection", "#edab49"],
  sharp: ["SHARP", "#56c2e6"],
  sapiens: ["Sapiens2", "#de799e"],
  sapiens1: ["Sapiens2", "#de799e"],
  sharp_natif: ["SHARP", "#56c2e6"],
  gnm: ["GNM", "#81b5eb"],
  p3d: ["Pixel3DMM", "#9fd08a"],
  avatar: ["FlexAvatar", "#f0a35e"],
  facelift: ["FaceLift", "#e8c65a"],
  orbite360: ["Orbit 360", "#79c98f"],
  match: ["MATCH", "#7fd1b9"],
  lam: ["LAM", "#d9a7c7"],
  uika: ["UIKA", "#a7c7d9"],
  gagavatar: ["GAGAvatar", "#c7d9a7"],
  worldmirror: ["WorldMirror 2", "#d9c7a7"],
  worldmirror3: ["WorldMirror 3", "#d9b487"],
  orbit: ["Generated orbit", "#79c98f"],
  upscale: ["Upscaled", "#c9b3f0"],
  uvfacefusion: ["UVFaceFusion", "#c9a0ff"],
  faceanything: ["Face Anything", "#ffb3a7"],
  sam3d: ["SAM 3D Body", "#81b5eb"],
  gnm_body: ["GNM Body", "#81b5eb"],
  anny: ["Anny Body", "#81b5eb"],
};
import type { Hair } from "./hair";
import type { Axis } from "./warp";
import { stacked, tabName, type Side } from "./family";
export type Item = {
  job?: string;
  id: string;
  file: string;
  modifier?: string | null;
  active?: boolean;
  /** Force du fix en %, 100 = tel que calculé. */
  force?: number;
  /** Rang dans la pile de fix, 0 en haut. */
  order?: number;
  /** Images d'une orbite, rangées à côté de la vidéo. */
  frames?: string;
  count?: number;
  /** Mélange de deux générations. */
  mix?: { a: string; b: string; kind: string; names: string[] } & Record<
    string,
    unknown
  >;
  /** Version finale : maillage enregistré avec ses fix. */
  version?: number;
  /** Réglages de coiffure. */
  hair?: Hair;
  /** Expression weights, 0 to 1. */
  morphs?: Record<string, number>;
  /** Times the file was computed again in place. */
  stamp?: number;
  /** Focal length of a test. */
  tried?: number;
  track?: {
    images: number;
    fps: number;
    unit: string;
    reference: string | null;
    points: Record<string, { range: number | null; lost: number }>;
    camera_fixed: boolean | null;
  };
  recipe?: { cle: string; nom: string; force: number }[];
  unloaded?: boolean;
  pose?: number[];
  /** Splat enregistré après transformation ou déformation. */
  transform?: number[];
  /** Axe du visage trouvé, et déformation enregistrée autour de lui. */
  axis?: Axis;
  warp?: number[];
  native?: string;
  group?: string;
  source?: string;
  generation?: {
    moteur: string;
    focale?: number;
    base?: string | null;
    valeurs?: Record<string, string | number | boolean>;
    media?: string[];
    frames?: number;
    parts?: string[];
    body?: Record<string, string | number | boolean> | null;
    before?: boolean;
    after?: boolean;
  };
  head?: boolean;
  versions?: string[];
  parent?: string;
  name: string;
  kind: keyof typeof icons;
  engine?: string;
  focal: number;
  fov?: number;
  settings?: { focal: number; crop: number; tool: string };
};
const groups = { mesh: "Parts", gs: "Splats", cloud: "Points", map: "Maps" };
export const generated = (item: Item) =>
  ["gs", "mesh", "cloud"].includes(item.kind);
const root = (x: Item) => generated(x) && !(x.native && x.parent);

/** « GNM head 2 », « FaceLift splats 1 » : un nom clair et stable pour chaque génération. */
export function titled(all: Item[]) {
  const count = new Map<string, number>();
  return all.map((x) => {
    if (!x.native || x.parent || !generated(x)) return x;
    const body = x.generation?.body?.moteur as string | undefined,
      kind = body
        ? ""
        : x.head
          ? " head"
          : { mesh: " mesh", gs: " splats", cloud: " points" }[x.kind as "gs"],
      engine = body ?? x.engine ?? "",
      label = (engines[engine]?.[0] ?? engine) + kind,
      n = (count.get(label) ?? 0) + 1;
    count.set(label, n);
    return { ...x, name: label + " " + n };
  });
}

export function Library({
  items,
  selected,
  pick,
  children,
  unload,
  toggle,
  tabOf,
  empty,
}: {
  items: Item[];
  selected: string[];
  pick: (x: Item, add: boolean) => void;
  children?: React.ReactNode;
  unload: (x: Item) => void;
  toggle: (x: Item) => void;
  tabOf: (key: string) => string;
  /** Fixes that fill the same empty areas. */
  empty: string[];
}) {
  // plis changés à la main ; sinon chaque groupe garde son état de départ
  const [folds, setFolds] = useState<Record<string, boolean>>({});
  const chosen = items.filter((v) => selected.includes(v.id));
  /** Vrai si l'objet choisi est rangé quelque part sous x. */
  function holds(x: Item): boolean {
    return items.some(
      (y) =>
        (y.parent === x.id || (!y.parent && y.source === x.id)) &&
        (selected.includes(y.id) || holds(y)),
    );
  }
  function group(
    key: string,
    title: string,
    list: Item[],
    start: boolean,
    show: (x: Item) => React.ReactNode = row,
  ) {
    if (!list.length) return null;
    const open =
      folds[key] ??
      (start || list.some((y) => selected.includes(y.id) || holds(y)));
    return (
      <div key={key}>
        <button
          className="fold"
          aria-expanded={open}
          onClick={() => setFolds({ ...folds, [key]: !open })}
        >
          {open ? <ChevronDown /> : <ChevronRight />}
          {title}
        </button>
        {open && <div className="children">{list.map(show)}</div>}
      </div>
    );
  }
  function line(x: Item, inner?: React.ReactNode, note?: string) {
    const Icon = icons[x.kind] ?? ScanLine,
      engine = x.engine && (engines[x.engine] ?? [x.engine, "#81b5eb"]),
      index = selected.indexOf(x.id),
      closed = folds[x.id] === false;
    return (
      <div key={x.id}>
        <div
          className="asset"
          style={{ borderLeftColor: engine ? engine[1] : "transparent" }}
          data-selected={index >= 0}
        >
          {inner && (
            <button
              aria-label={closed ? "Unfold" : "Fold"}
              aria-expanded={!closed}
              onClick={() => setFolds({ ...folds, [x.id]: closed })}
            >
              {closed ? <ChevronRight /> : <ChevronDown />}
            </button>
          )}
          <button
            className="pick"
            draggable={generated(x)}
            onDragStart={(e) => {
              e.dataTransfer.setData("application/x-atelier-item", x.id);
              e.dataTransfer.effectAllowed = "copy";
            }}
            aria-pressed={index >= 0}
            onClick={(e) => pick(x, e.ctrlKey || e.metaKey)}
          >
            <Icon aria-label={x.kind} />
            <span>
              {x.name}
              {(note ?? engine) && <small>{note ?? engine![0]}</small>}
            </span>
          </button>
          {generated(x) && chosen.some(generated) && (
            <button
              aria-label={"Compare " + x.name}
              title="Compare side by side"
              onClick={() => pick(x, true)}
            >
              {index >= 0 ? "AB"[index] : "+"}
            </button>
          )}
          {generated(x) &&
            !items.some(
              (v) => v.id === x.parent && x.native && v.group === x.group,
            ) && (
              <button
                aria-label={"Unload " + x.name}
                title="Unload from the workspace (files are kept)"
                onClick={() => unload(x)}
              >
                ✕
              </button>
            )}
        </div>
        {inner && !closed && <div className="children">{inner}</div>}
      </div>
    );
  }
  function fix(x: Item) {
    return (
      <div
        key={x.id}
        className="asset fix"
        data-selected={selected.includes(x.id)}
        data-on={!!x.active}
      >
        <button
          role="switch"
          aria-checked={!!x.active}
          aria-label={x.name}
          title={x.active ? "Turn this fix off" : "Turn this fix on"}
          onClick={() => toggle(x)}
        >
          {x.active ? <Eye /> : <EyeOff />}
        </button>
        <button className="pick" onClick={() => pick(x, false)}>
          {x.name.replace("Fix · ", "")}
          {x.active && (x.force ?? 100) !== 100 && ` · ${x.force}%`}
        </button>
        <button
          aria-label={"Unload " + x.name}
          title="Unload from the workspace (files are kept)"
          onClick={() => unload(x)}
        >
          ✕
        </button>
      </div>
    );
  }
  function row(x: Item): React.ReactNode {
    const under = items.filter((y) => y.parent === x.id);
    if (!generated(x)) {
      const made = items.filter(
          (y) => root(y) && !y.parent && y.source === x.id,
        ),
        parts = [
          ...made.map(row),
          ...under.filter(generated).map(row),
          group(
            x.id + "analyses",
            "Analyses and variants (" +
              under.filter((y) => !generated(y)).length +
              ")",
            under.filter((y) => !generated(y)),
            false,
          ),
        ].filter(Boolean);
      return line(x, parts.length ? parts : undefined);
    }
    const mods = stacked(
        under.filter((y) => y.modifier),
        empty,
      ),
      own = under.filter(
        (y) => y.group === x.group && y.kind in groups && !!y.native,
      ),
      rest = under.filter((y) => !mods.includes(y) && !own.includes(y));
    const inner = [
      ...(Object.keys(tabName) as Side[]).map((side) => {
        const list = mods.filter((y) => tabOf(y.modifier!) === side),
          on = list.filter((y) => y.active).length;
        return group(
          x.id + side,
          `${tabName[side]} (${on} of ${list.length} on)`,
          list,
          true,
          fix,
        );
      }),
      group(
        x.id + "versions",
        `Final versions (${rest.filter((y) => y.version).length})`,
        rest.filter((y) => y.version),
        true,
      ),
      group(
        x.id + "autres",
        `Other results (${rest.filter((y) => !y.version).length})`,
        rest.filter((y) => !y.version),
        true,
      ),
      group(x.id + "fichiers", `Files (${own.length})`, own, false),
    ].filter(Boolean);
    return line(
      x,
      inner.length ? inner : undefined,
      x.mix
        ? "mix, originals kept"
        : x.version
          ? x.recipe?.map((r) => r.nom).join(", ") || "no fix"
          : x.transform
            ? "transformed, original kept"
            : x.generation && !x.generation.base
              ? "raw output" +
                (x.generation.focale ? " · " + x.generation.focale + " mm" : "")
              : undefined,
    );
  }
  const alone = items.filter(
    (x) => root(x) && !x.parent && !items.some((v) => v.id === x.source),
  );
  return (
    <aside>
      <section>
        <h2>Photos and videos</h2>
        {items.filter((x) => !x.parent && !generated(x)).map(row)}
        {alone.length > 0 && <h2>Without photo</h2>}
        {alone.map(row)}
        {children}
      </section>
    </aside>
  );
}

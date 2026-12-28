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
  orbite360: ["Orbite 360", "#79c98f"],
  match: ["MATCH", "#7fd1b9"],
};
import type { Hair } from "./hair";
import type { Axis } from "./warp";
import { tabName, type Side } from "./family";
export type Item = {
  job?: string;
  id: string;
  file: string;
  modifier?: string | null;
  active?: boolean;
  /** Force du fix en %, 100 = tel que calculé. */
  force?: number;
  /** Version finale : maillage enregistré avec ses fix. */
  version?: number;
  /** Réglages de coiffure. */
  hair?: Hair;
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
const groups = { mesh: "Pièces", gs: "Splats", cloud: "Points", map: "Cartes" };
export const generated = (item: Item) =>
  ["gs", "mesh", "cloud"].includes(item.kind);
const root = (x: Item) => generated(x) && !(x.native && x.parent);

/** « Tête GNM 2 », « Splat FaceLift 1 » : un nom clair et stable pour chaque génération. */
export function titled(all: Item[]) {
  const count = new Map<string, number>();
  return all.map((x) => {
    if (!x.native || x.parent || !generated(x)) return x;
    const kind = x.head
        ? "Tête"
        : { mesh: "Maillage", gs: "Splat", cloud: "Points" }[x.kind as "gs"],
      label = kind + " " + (engines[x.engine ?? ""]?.[0] ?? x.engine ?? ""),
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
}: {
  items: Item[];
  selected: string[];
  pick: (x: Item, add: boolean) => void;
  children?: React.ReactNode;
  unload: (x: Item) => void;
  toggle: (x: Item) => void;
  tabOf: (key: string) => string;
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
              aria-label={closed ? "Déplier" : "Replier"}
              aria-expanded={!closed}
              onClick={() => setFolds({ ...folds, [x.id]: closed })}
            >
              {closed ? <ChevronRight /> : <ChevronDown />}
            </button>
          )}
          <button
            className="pick"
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
              aria-label={"Comparer " + x.name}
              title="Comparer côte à côte"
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
                aria-label={"Retirer " + x.name}
                title="Retirer du workspace (les fichiers sont gardés)"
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
          title={x.active ? "Couper ce fix" : "Activer ce fix"}
          onClick={() => toggle(x)}
        >
          {x.active ? <Eye /> : <EyeOff />}
        </button>
        <button className="pick" onClick={() => pick(x, false)}>
          {x.name.replace("Fix · ", "")}
          {x.active && (x.force ?? 100) !== 100 && ` · ${x.force} %`}
        </button>
        <button
          aria-label={"Retirer " + x.name}
          title="Retirer du workspace (les fichiers sont gardés)"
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
            "Analyses et variantes (" +
              under.filter((y) => !generated(y)).length +
              ")",
            under.filter((y) => !generated(y)),
            false,
          ),
        ].filter(Boolean);
      return line(x, parts.length ? parts : undefined);
    }
    const mods = under.filter((y) => y.modifier),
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
          `${tabName[side]} (${on} actif${on > 1 ? "s" : ""} sur ${list.length})`,
          list,
          true,
          fix,
        );
      }),
      group(
        x.id + "versions",
        `Versions finales (${rest.filter((y) => y.version).length})`,
        rest.filter((y) => y.version),
        true,
      ),
      group(
        x.id + "autres",
        `Autres calculs (${rest.filter((y) => !y.version).length})`,
        rest.filter((y) => !y.version),
        true,
      ),
      group(x.id + "fichiers", `Fichiers (${own.length})`, own, false),
    ].filter(Boolean);
    return line(
      x,
      inner.length ? inner : undefined,
      x.version
        ? x.recipe?.map((r) => r.nom).join(", ") || "sans fix"
        : x.transform
          ? "transformé, original conservé"
          : x.generation && !x.generation.base
            ? "base brute" +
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
        <h2>Photos</h2>
        {items.filter((x) => !x.parent && !generated(x)).map(row)}
        {alone.length > 0 && <h2>Sans photo</h2>}
        {alone.map(row)}
        {children}
      </section>
    </aside>
  );
}

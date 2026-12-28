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
};
export type Item = {
  job?: string;
  id: string;
  file: string;
  modifier?: string | null;
  active?: boolean;
  unloaded?: boolean;
  pose?: number[];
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
/** Pièce ou carte livrée avec x, par opposition à un fix rangé sous x. */
const piece = (x: Item, y: Item) =>
  !!x.native && y.group === x.group && y.kind in groups;
export const generated = (item: Item) =>
  ["gs", "mesh", "cloud"].includes(item.kind);
export function Library({
  items,
  selected,
  pick,
  children,
  unload,
}: {
  items: Item[];
  selected: string[];
  pick: (x: Item, add: boolean) => void;
  children?: React.ReactNode;
  unload: (x: Item) => void;
}) {
  const [fold, setFold] = useState<string[]>([]),
    [opened, setOpened] = useState<string[]>([]);
  function row(x: Item) {
    const children = items.filter(
        (y) => y.parent === x.id && (!generated(y) || !!y.native),
      ),
      closed = fold.includes(x.id);
    const Icon = icons[x.kind] ?? ScanLine,
      engine = x.engine && (engines[x.engine] ?? [x.engine, "#81b5eb"]),
      index = selected.indexOf(x.id);
    return (
      <div key={x.id}>
        <div
          className="asset"
          style={{ borderLeftColor: engine ? engine[1] : "transparent" }}
          data-selected={index >= 0}
        >
          {children.length > 0 && (
            <button
              aria-label={closed ? "Déplier" : "Replier"}
              aria-expanded={!closed}
              onClick={() =>
                setFold(
                  closed ? fold.filter((v) => v !== x.id) : [...fold, x.id],
                )
              }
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
              {engine && (
                <small>
                  {engine[0]}
                  {x.modifier && (x.active ? " · actif" : " · coupé")}
                </small>
              )}
            </span>
          </button>
          {generated(x) &&
            selected.some((id) =>
              items.some((v) => v.id === id && generated(v)),
            ) && (
              <button aria-label="Comparer" onClick={() => pick(x, true)}>
                {index >= 0 ? "AB"[index] : "+"}
              </button>
            )}
          {generated(x) &&
            !items.some((v) => v.id === x.parent && piece(v, x)) && (
              <button
                aria-label={"Retirer " + x.name}
                title="Retirer du workspace (les fichiers sont gardés)"
                onClick={() => unload(x)}
              >
                ✕
              </button>
            )}
        </div>
        {!closed && children.length > 0 && (
          <div className="children">
            {children.filter((y) => !piece(x, y)).map(row)}
            {(["mesh", "gs", "cloud", "map"] as const).map((kind) => {
              const group = children.filter(
                  (y) => y.kind === kind && piece(x, y),
                ),
                key = x.id + kind,
                shown =
                  opened.includes(key) ||
                  group.some((y) => selected.includes(y.id));
              return (
                group.length > 0 && (
                  <div key={kind}>
                    <button
                      className="fold"
                      aria-expanded={shown}
                      onClick={() =>
                        setOpened(
                          opened.includes(key)
                            ? opened.filter((v) => v !== key)
                            : [...opened, key],
                        )
                      }
                    >
                      {shown ? <ChevronDown /> : <ChevronRight />}
                      {groups[kind]} ({group.length})
                    </button>
                    {shown && group.map(row)}
                  </div>
                )
              );
            })}
          </div>
        )}
      </div>
    );
  }
  return (
    <aside>
      {[false, true].map((out) => (
        <section key={String(out)}>
          <h2>{out ? "Générations" : "Inputs"}</h2>
          {items
            .filter((x) =>
              out
                ? generated(x) && !(x.native && x.parent)
                : !x.parent && !generated(x),
            )
            .map(row)}
          {out && children}
        </section>
      ))}
    </aside>
  );
}

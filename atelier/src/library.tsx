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
  id: string;
  file: string;
  pose?: number[];
  native?: string;
  source?: string;
  generation?: { moteur: string };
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
export const generated = (item: Item) =>
  ["gs", "mesh", "cloud"].includes(item.kind);
export function Library({
  items,
  selected,
  pick,
}: {
  items: Item[];
  selected: string[];
  pick: (x: Item, add: boolean) => void;
}) {
  const [fold, setFold] = useState<string[]>([]);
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
              {engine && <small>{engine[0]}</small>}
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
        </div>
        {!closed && children.length > 0 && (
          <div className="children">{children.map(row)}</div>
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
        </section>
      ))}
    </aside>
  );
}

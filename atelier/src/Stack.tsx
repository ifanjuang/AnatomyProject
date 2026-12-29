import { useRef, useState } from "react";
import { GripVertical, ScanEye } from "lucide-react";
import type { Item } from "./library";
import { family, moved, titleOf, toggled } from "./family";

/** Computed fixes, top first: switch, strength, and a handle to change the order. */
export function FixStack({
  mods,
  empty,
  single,
  activate,
  reorder,
  force,
  open,
}: {
  mods: Item[];
  empty: string[];
  /** Splats: one fix shown at a time, so the order means nothing. */
  single: boolean;
  activate: (ids: string[]) => void;
  reorder: (ids: string[]) => void;
  force: (item: Item, value: number, done: boolean) => void;
  open: (item: Item) => void;
}) {
  const [draft, set] = useState<string[]>(),
    box = useRef<HTMLDivElement>(null);
  const ids = draft ?? mods.map((v) => v.id),
    shown = ids.flatMap((id) => mods.find((v) => v.id === id) ?? []);
  /** Row under the finger, from the middle of each row. */
  function place(y: number) {
    const rows = Array.from(box.current!.children).map((n) =>
      n.getBoundingClientRect(),
    );
    const n = rows.findIndex((r) => y < r.top + r.height / 2);
    return n < 0 ? rows.length : n;
  }
  return (
    <div ref={box} className="stack">
      {shown.map((mod, i) => {
        const hair = family(mod.modifier!, empty) === "cheveux";
        return (
          <div
            className="row"
            key={mod.id}
            data-drag={draft && mod.id === dragged.id}
          >
            <div className="mod" data-on={!!mod.active}>
              {!single && (
                <button
                  className="grip"
                  aria-label={`Move ${titleOf(mod)}, position ${i + 1} of ${shown.length}`}
                  title="Drag to change the order (or arrow keys)"
                  onPointerDown={(e) => {
                    e.currentTarget.setPointerCapture(e.pointerId);
                    dragged.id = mod.id;
                    set(mods.map((v) => v.id));
                  }}
                  onPointerMove={(e) => {
                    if (!draft) return;
                    const from = draft.indexOf(mod.id),
                      to = place(e.clientY),
                      next = moved(draft, mod.id, to > from ? to - 1 : to);
                    if (next.join() !== draft.join()) set(next);
                  }}
                  onPointerUp={() => {
                    if (draft && draft.join() !== mods.map((v) => v.id).join())
                      reorder(draft);
                    set(undefined);
                  }}
                  onPointerCancel={() => set(undefined)}
                  onKeyDown={(e) => {
                    const step = { ArrowUp: -1, ArrowDown: 1 }[e.key];
                    if (!step || i + step < 0 || i + step >= shown.length)
                      return;
                    e.preventDefault();
                    reorder(moved(ids, mod.id, i + step));
                  }}
                >
                  <GripVertical />
                </button>
              )}
              <button
                role="switch"
                aria-checked={!!mod.active}
                aria-label={titleOf(mod)}
                onClick={() => activate(toggled(mods, mod, empty))}
              >
                {mod.active ? "On" : "Off"}
              </button>
              <span>{titleOf(mod)}</span>
              {!hair && (
                <button
                  className="grip"
                  style={{ cursor: "pointer" }}
                  aria-label={"View alone " + titleOf(mod)}
                  title="View this fix alone"
                  onClick={() => open(mod)}
                >
                  <ScanEye />
                </button>
              )}
            </div>
            {mod.active && !single && !hair && (
              <label className="force">
                Strength
                <input
                  type="range"
                  min={0}
                  max={150}
                  step={5}
                  value={mod.force ?? 100}
                  onChange={(e) => force(mod, +e.target.value, false)}
                  onPointerUp={(e) => force(mod, +e.currentTarget.value, true)}
                  onKeyUp={(e) => force(mod, +e.currentTarget.value, true)}
                />
                <output>{mod.force ?? 100}%</output>
              </label>
            )}
          </div>
        );
      })}
    </div>
  );
}
/** Row being dragged; one at a time in the page. */
const dragged = { id: "" };

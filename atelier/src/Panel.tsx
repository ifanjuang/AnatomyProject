import type { Saved } from "./Layers";
import { wording, zonesIn } from "./mannequin";
import { useState } from "react";
import {
  ArrowRightLeft,
  Blend,
  Crop,
  Download,
  Layers,
  Move3d,
  Palette,
  ScanFace,
  Search,
  SlidersHorizontal,
  Sparkles,
  Wrench,
  type LucideIcon,
} from "lucide-react";
import { Hint } from "./Hint";
import type { Item } from "./library";
import type { Bridge, Values } from "./Native";
import { Media, type MediaTools } from "./Generate";
import { FixStack } from "./Stack";
import { piece, stacked, tabOf, titleOf, type Side } from "./family";

const icons: Record<string, LucideIcon> = {
  Generation: Sparkles,
  Generate: Sparkles,
  Inspect: Search,
  Definition: SlidersHorizontal,
  Modify: Crop,
  Transform: Move3d,
  Fix: Wrench,
  Details: ScanFace,
  Materials: Palette,
  Mix: Blend,
  Convert: ArrowRightLeft,
  Export: Download,
  Map: Layers,
};
/** One icon per section, its name on hover; the open one is written below. */
export function Tabs({
  names,
  value,
  change,
}: {
  names: string[];
  value: string;
  change: (name: string) => void;
}) {
  return (
    <>
      <nav role="tablist" aria-label="Settings" className="tabs">
        {names.map((name, i) => (
          <button
            key={name}
            role="tab"
            aria-selected={name === value}
            aria-label={name}
            data-name={name}
            tabIndex={name === value ? 0 : -1}
            onClick={() => change(name)}
            onKeyDown={(e) => {
              const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
              if (!step) return;
              const n = (i + step + names.length) % names.length;
              change(names[n]);
              (
                e.currentTarget.parentElement!.children[n] as HTMLElement
              ).focus();
            }}
          >
            <Icon name={name} />
          </button>
        ))}
      </nav>
      <h2 className="section">{value}</h2>
    </>
  );
}

const Icon = ({ name }: { name: string }) => {
  const Shown = icons[name] ?? Layers;
  return <Shown />;
};

export type Fixable = { cle: string; groupe: string; nom: string };
const head = (engine?: string) => engine === "gnm" || engine === "p3d";

/** Corrections du moteur qui a produit l'objet, pour un onglet. */
export function fixesOf(item: Item, bridge: Bridge, tab: string): Fixable[] {
  const id = item.generation?.moteur;
  if (head(id))
    return bridge.headOptions.fixes.filter(
      (f) => f.onglet === tab && f.topologie === "tete",
    );
  const engine = bridge.engines.find((e) => e.cle === id);
  if (!engine || tab !== "fix") return [];
  return engine.parametres
    .filter((p) => engine.fixes.includes(p.cle))
    .map((p) => ({ cle: p.cle, groupe: engine.nom, nom: p.nom }));
}

/** Avant les sorties brutes, les réglages effectifs n'étaient pas enregistrés. */
export const known = (item: Item, bridge: Bridge) =>
  !head(item.generation?.moteur) ||
  bridge.headOptions.fixes.some(
    (f) => f.cle in (item.generation?.valeurs ?? {}),
  );

/** Cocher des fix puis recalculer : toujours une nouvelle génération à côté. */
export function Recalculate({
  item,
  bridge,
  tab,
  blocked,
  run,
}: {
  item: Item;
  bridge: Bridge;
  tab: "fix" | "details";
  blocked: string;
  run: (values: Values) => void;
}) {
  const fixes = fixesOf(item, bridge, tab),
    before: Values = item.generation?.valeurs ?? {},
    sized = tab === "details" && head(item.generation?.moteur),
    size = String(before.texture ?? "2048");
  const [draft, set] = useState<Values>({});
  const on = (key: string) => Boolean(draft[key] ?? before[key] ?? false);
  const changed = [
    ...fixes.filter((f) => on(f.cle) !== Boolean(before[f.cle])),
    ...(sized && String(draft.texture ?? size) !== size
      ? [{ nom: "Texture " + draft.texture }]
      : []),
  ];
  if (!fixes.length) return <p>No known fix for the engine of this object.</p>;
  if (!known(item, bridge))
    return (
      <p>
        Computed before raw outputs existed: its fixes were on but not recorded.
        Generate again from the Generation tab to start from a raw output.
      </p>
    );
  const tick = (value: boolean) =>
    set({ ...draft, ...Object.fromEntries(fixes.map((f) => [f.cle, value])) });
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        run({ ...before, ...draft });
      }}
    >
      <div className="pair">
        <button type="button" onClick={() => tick(true)}>
          Tick all
        </button>
        <button type="button" onClick={() => tick(false)}>
          Untick all
        </button>
      </div>
      {Array.from(new Set(fixes.map((f) => f.groupe))).map((group) => (
        <fieldset key={group}>
          <legend>{group}</legend>
          {fixes
            .filter((f) => f.groupe === group)
            .map((f) => (
              <label key={f.cle} className="check">
                <input
                  type="checkbox"
                  checked={on(f.cle)}
                  onChange={(e) => set({ ...draft, [f.cle]: e.target.checked })}
                />
                <span>
                  {f.nom}
                  {Boolean(before[f.cle]) && (
                    <small>already in this object</small>
                  )}
                </span>
              </label>
            ))}
        </fieldset>
      ))}
      {sized && (
        <label>
          Texture size
          <select
            value={String(draft.texture ?? size)}
            onChange={(e) => set({ ...draft, texture: e.target.value })}
          >
            {bridge.headOptions.textures.map((n) => (
              <option key={n}>{n}</option>
            ))}
          </select>
        </label>
      )}
      <small>
        {blocked ||
          (changed.length
            ? "Changes: " + changed.map((f) => f.nom).join(", ")
            : "Tick one fix at a time to see what it brings.")}
      </small>
      <button className="primary" disabled={!!blocked || !changed.length}>
        Run the fixes
      </button>
      <small>
        Computed again from the photo with these fixes. The result goes on the
        left, under the raw generation, which never changes.
      </small>
    </form>
  );
}

/** Fix d'une tête pour un onglet : en haut la pile des fix calculés, en bas ceux qu'on peut ajouter. */
export function Modifiers({
  side,
  children,
  base,
  items,
  bridge,
  running,
  progress,
  queue,
  blocked,
  tools,
  main,
  bare,
  strip,
  compute,
  activate,
  reorder,
  force,
  finish,
  together,
  open,
  cancel,
}: {
  side: Side;
  /** Contenu propre à l'onglet, entre la pile et les fix à ajouter. */
  children?: React.ReactNode;
  base: Item;
  items: Item[];
  bridge: Bridge;
  running?: string;
  progress: string;
  queue: string[];
  blocked: string;
  bare: boolean;
  strip: (bare: boolean) => void;
  compute: (keys: string[], media: string[], frames: number) => void;
  reorder: (ids: string[]) => void;
  tools: MediaTools;
  /** Photo the head was made from. */
  main?: Item;
  activate: (ids: string[]) => void;
  force: (item: Item, value: number, done: boolean) => void;
  finish: () => void;
  together: (values: Values) => void;
  open: (item: Item) => void;
  cancel: (key: string) => void;
}) {
  const [picked, choose] = useState<string[]>([]),
    [media, add] = useState<string[]>([]),
    [frames, take] = useState(16);
  const before: Values = base.generation?.valeurs ?? {},
    [size, resize] = useState(String(before.texture ?? "2048"));
  if (!known(base, bridge))
    return (
      <p>
        Computed before raw outputs existed: its fixes were on but not recorded.
        Generate again from the Generation tab to start from a raw output.
      </p>
    );
  const { fixes, empty } = bridge.headOptions,
    name = (key: string) => fixes.find((f) => f.cle === key)?.nom ?? key,
    swap = base.kind === "gs",
    engine =
      { gnm: "GNM", p3d: "Pixel3DMM" }[base.generation?.moteur ?? ""] ?? "",
    all = stacked(
      items.filter((v) => v.parent === base.id && v.modifier),
      empty,
    ),
    here = (key: string) => tabOf(key, bridge) === side,
    mods = all.filter((v) => here(v.modifier!)),
    lit = all.filter((v) => v.active),
    free = fixes.filter(
      (f) =>
        (!base.mix ||
          (/^recette_/.test(f.cle) && /^(pile|splats)$/.test(base.mix.kind))) &&
        f.onglet === side &&
        f.topologie === (swap ? "splats" : "tete") &&
        f.moteurs.includes(base.generation?.moteur ?? "") &&
        !mods.some((v) => v.modifier === f.cle) &&
        running !== f.cle &&
        !queue.includes(f.cle) &&
        !before[f.cle],
    ),
    chosen = free.filter((f) => picked.includes(f.cle)),
    minutes = chosen.reduce((n, f) => n + f.minutes, 0),
    needs = Math.max(0, ...chosen.map((f) => f.photos ?? 0)),
    given = media.reduce((n, id) => {
      const v = items.find((i) => i.id === id);
      return n + (v ? (v.kind === "video" ? frames : 1) : 0);
    }, 0);
  return (
    <>
      <div className="mod">
        <h3>
          Active zone
          <small>
            {bare
              ? "raw output shown"
              : all.length
                ? `${lit.length} of ${all.length} on`
                : "no fix yet"}
          </small>
        </h3>
        {lit.length > 0 && (
          <button aria-pressed={bare} onClick={() => strip(!bare)}>
            {bare ? "Show the fixes" : "Show the raw output"}
          </button>
        )}
      </div>
      {side === "fix" && swap && (
        <small>One splat fix is shown at a time.</small>
      )}
      {all.length > 0 && (
        <>
          <FixStack
            mods={all}
            empty={empty}
            single={swap}
            activate={(ids) => {
              strip(false);
              activate(ids);
            }}
            reorder={reorder}
            force={force}
            open={open}
          />
          {!swap && all.length > 1 && (
            <small>
              Drag the handle to change the order. A fill or a repaint covers
              what is below it; other fixes add up.
            </small>
          )}
        </>
      )}
      {running && here(running) && (
        <div className="row mod" role="status">
          <span>{fixName(fixes, running)}</span>
          <small>{progress || "Computing"}</small>
        </div>
      )}
      {queue.filter(here).map((key) => (
        <div className="row mod" key={key}>
          <span>{fixName(fixes, key)}</span>
          <small>waiting</small>
          <button
            aria-label={"Remove from the queue " + name(key)}
            onClick={() => cancel(key)}
          >
            ✕
          </button>
        </div>
      ))}
      {children}
      {side === "fix" && !swap && lit.length > 0 && (
        <>
          <button className="primary" disabled={bare} onClick={finish}>
            Create the final version
          </button>
          <small>
            Saves the head as shown, with fixes, details, order and strength, in
            one file to export.
          </small>
        </>
      )}
      {free.length > 0 && side === "fix" && <h3>Add fixes</h3>}
      {Array.from(new Set(free.map((f) => f.groupe))).map((group, i) => (
        <details key={group} open={i === 0}>
          <summary>
            {group} ({free.filter((f) => f.groupe === group).length})
          </summary>
          {free
            .filter((f) => f.groupe === group)
            .map((f) => (
              <label key={f.cle} className="check">
                <input
                  type="checkbox"
                  checked={picked.includes(f.cle)}
                  onChange={(e) =>
                    choose(
                      e.target.checked
                        ? [...picked, f.cle]
                        : picked.filter((k) => k !== f.cle),
                    )
                  }
                />
                <span>
                  {f.nom}
                  {f.propre && <small>{engine} only</small>}
                </span>
                <Hint title={f.nom}>
                  <p>{f.texte}</p>
                  {f.aide && <p>{f.aide}</p>}
                  <div>
                    <i>Time</i> about {f.minutes} min
                  </div>
                </Hint>
              </label>
            ))}
          {group === "Empty areas" && (
            <small>
              Fills the skin the photo does not see: it is invented. If the
              other head does not exist yet, it is made first.
            </small>
          )}
        </details>
      ))}
      {needs > 0 && (
        <Media
          main={main}
          tools={tools}
          value={media}
          change={add}
          frames={frames}
          setFrames={take}
          sequence
        />
      )}
      {free.length > 0 && (
        <button
          className={chosen.length ? "stick primary" : undefined}
          disabled={!chosen.length || given < needs}
          onClick={() => {
            compute(
              chosen.map((f) => f.cle),
              needs ? media : [],
              frames,
            );
            choose([]);
          }}
        >
          {chosen.length
            ? given < needs
              ? `Add ${needs} image${needs > 1 ? "s" : ""} in Input media`
              : `Compute ${chosen.length} fix${chosen.length > 1 ? "es" : ""} · about ${minutes} min`
            : "Tick fixes to compute"}
        </button>
      )}
      {side === "fix" && !swap && (
        <>
          <h3>Engine fixes · {engine}</h3>
          <small>
            {engine === "GNM"
              ? "Cornea and iris, for GNM only, are in the Details tab."
              : "No fix specific to this engine."}
          </small>
        </>
      )}
      {side === "materiaux" && (
        <details>
          <summary>Full recomputation from the photo</summary>
          <label>
            Texture size
            <select value={size} onChange={(e) => resize(e.target.value)}>
              {bridge.headOptions.textures.map((n) => (
                <option key={n}>{n}</option>
              ))}
            </select>
          </label>
          <button
            disabled={!!blocked}
            onClick={() =>
              together({
                ...before,
                ...Object.fromEntries(
                  lit
                    .filter(
                      (v) =>
                        !v.modifier!.startsWith("remplir_") &&
                        fixes.some((f) => f.cle === v.modifier),
                    )
                    .map((v) => [v.modifier!, true]),
                ),
                texture: size,
              })
            }
          >
            Compute again with the active fixes
          </button>
          <small>
            {blocked ||
              "Slower, at 100% strength. Useful to change the texture size or convert to MHR or MetaHuman. Areas taken from FlexAvatar or FaceLift, hair and iris are not included."}
          </small>
        </details>
      )}
    </>
  );
}
const fixName = (fixes: Bridge["headOptions"]["fixes"], key: string) => {
  const f = fixes.find((v) => v.cle === key);
  if (key.startsWith("cheveux_")) return "Hair";
  if (key === "poils") return "Fine hair";
  if (key === "expressions") return "Expressions and teeth";
  if (key.startsWith("seg_"))
    return (
      (key.startsWith("seg_hide") ? "Hide: " : "Keep only: ") +
      key.slice(12).replace(/_/g, ", ").replace(/-/g, " ")
    );
  if (key.startsWith("iris_")) return "Iris";
  if (key.startsWith("ia_")) return "Experimental fix";
  return f ? (f.groupe === "Empty areas" ? "Empty areas · " : "") + f.nom : key;
};
/** Ce qui a été demandé au moteur, en clair. */
export function Recipe({ item, bridge }: { item: Item; bridge?: Bridge }) {
  if (item.version)
    return (
      <p>
        Final version ·{" "}
        {item.recipe?.map((r) => `${r.nom} ${r.force}%`).join(", ") || "no fix"}
      </p>
    );
  if (item.mix)
    return (
      <p>
        Mix ·{" "}
        {item.mix.names
          .map((n) => bridge?.cards.find((c) => c.cle === n)?.nom ?? n)
          .join(" + ")}{" "}
        {item.mix.kind === "pile"
          ? (item.mix.layers as Saved[]).map((l, i) => (
              <small key={i} style={{ display: "block" }}>
                Layer {i + 1} from the top · {wording(l.zones, zonesIn(true))} ·
                soft edge {l.blend} mm
              </small>
            ))
          : ` · ${item.mix.zone} · ${item.mix.mode}`}
      </p>
    );
  if (!item.generation)
    return <p>Object loaded without a generation: settings unknown.</p>;
  const active = bridge
    ? [
        ...fixesOf(item, bridge, "fix"),
        ...fixesOf(item, bridge, "details"),
        ...fixesOf(item, bridge, "materiaux"),
      ]
        .filter((f) => item.generation!.valeurs?.[f.cle])
        .map((f) => f.nom)
    : [];
  if (
    item.modifier &&
    (item.kind === "gs" ||
      piece(item.modifier) ||
      /^(iris|seg)_/.test(item.modifier))
  )
    active.push(titleOf(item));
  return (
    <>
      <p>
        Engine ·{" "}
        {{ gnm: "GNM", p3d: "Pixel3DMM" }[item.generation.moteur] ??
          bridge?.engines.find((e) => e.cle === item.generation!.moteur)?.nom ??
          item.generation.moteur}
        {item.generation.focale ? " · " + item.generation.focale + " mm" : ""}
      </p>
      <p>
        {bridge && !known(item, bridge)
          ? "Fixes · on, not recorded (old version)"
          : active.length
            ? "Fixes · " + active.join(", ")
            : "Raw output · no fix"}
      </p>
      <details>
        <summary>Requested settings</summary>
        <pre>{JSON.stringify(item.generation, null, 2)}</pre>
      </details>
    </>
  );
}

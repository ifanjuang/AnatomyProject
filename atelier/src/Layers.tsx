import { useEffect, useMemo, useRef, useState } from "react";
import { GripVertical, Maximize2, X } from "lucide-react";
import { Tip } from "./Hint";
import { engines, type Item } from "./library";
import { moved } from "./family";
import type { Bridge } from "./Native";
import {
  clicked,
  drawing,
  owner,
  partOf,
  shortcut,
  shortcuts,
  whole,
  wording,
  zoneOf,
  zonesIn,
  type Figure,
  type Part,
  REACH,
  target,
} from "./mannequin";

/** What the workspace offers for a base: `why` tells what stops a result from being a layer. */
export type Offer = { id: string; why: string | null; full: boolean };
export type Saved = {
  id: string;
  zones: string[];
  mode: string;
  shape: number;
  colour: number;
  blend: number;
};
type Layer = Saved & {
  key: string;
  on: boolean;
  /** Being generated: the engine, and the results that were already there. */
  wait?: {
    engine: string;
    before: string[];
    seen?: boolean;
    failed?: boolean;
  };
  past: { zones: string[]; focus: Part }[];
};
/** Type of the data carried when a result is dragged from the left list. */
export const DRAG = "application/x-atelier-item";
const colour = (v?: Item) =>
    (v?.generation && engines[v.generation.moteur]?.[1]) || "#81b5eb",
  fresh = (): string => Math.random().toString(36).slice(2),
  layer = (id: string, more: Partial<Layer> = {}): Layer => ({
    key: fresh(),
    id,
    zones: [],
    mode: "replace",
    shape: 100,
    colour: 100,
    blend: 8,
    on: true,
    past: [],
    ...more,
  });

/** One flat view of the mannequin; the clicks are read by the parent. */
function View({
  figure,
  back,
  zoom,
  turn,
  fill,
  usable,
}: {
  figure: Figure;
  back: boolean;
  zoom: boolean;
  turn: number;
  fill: (key: string) => string;
  usable: string[];
}) {
  const { list, box } = useMemo(
    () => drawing(figure, back, turn, zoom),
    [figure, back, turn, zoom],
  );
  const thin = zoom ? 0.35 : 1.2;
  /** Invisible wider copies of the small zones, on top. */
  const reach = useMemo(() => {
    const wide = zoom
      ? REACH.map(([zone, mm]) => [(k: string) => zoneOf(k) === zone, mm])
      : [
          [(k: string) => partOf(k) === "body", 0],
          [(k: string) => zoneOf(k) === "neck", 30],
          [(k: string) => partOf(k) === "head", 70],
        ];
    return (wide as [(k: string) => boolean, number][]).flatMap(([is, mm]) => {
      const paths = new Map<string, string>();
      for (const v of list)
        if (mm && is(v.key))
          paths.set(v.key, (paths.get(v.key) ?? "") + v.path);
      return [...paths].map(([key, path]) => ({ key, path, mm }));
    });
  }, [list, zoom]);
  return (
    <figure data-view={zoom ? "head" : "person"}>
      <svg
        viewBox={box.join(" ")}
        role="img"
        aria-label={`${zoom ? "Head" : "Person"}, ${back ? "back" : "front"}`}
        dangerouslySetInnerHTML={{
          __html: list
            .map(({ key, path, border, dark }) => {
              const c = fill(key),
                tone = dark ? `color-mix(in srgb,${c},#0b0e12 9%)` : c,
                [view, zone, side] = key.split(":"),
                ok = usable.includes(key);
              return (
                `<path d="${path}" fill="${tone}" stroke="#11151b" stroke-opacity=".35" stroke-width="${thin}" data-k="${key}"${ok ? ` data-zone="${key}"` : ""}>` +
                `<title>${zone} · ${view[1] === "f" ? "front" : "back"} · person's ${side === "L" ? "left" : "right"}${ok ? "" : " · not in this layer"}</title></path>` +
                (border
                  ? `<path d="${border}" class="border" stroke-width="${thin * 3}"/>`
                  : "")
              );
            })
            .concat(
              reach
                .filter((v) => usable.includes(v.key))
                .map(
                  (v) =>
                    `<path d="${v.path}" class="reach" stroke-width="${v.mm}" data-zone="${v.key}"><title>${zoom ? zoneOf(v.key) : partOf(v.key) === "head" ? "head" : "neck"}</title></path>`,
                ),
            )
            .join(""),
        }}
      />
      <figcaption>
        {back ? "L" : "R"} ·{" "}
        <b>
          {zoom ? "Head" : "Person"}, {back ? "back" : "front"}
        </b>{" "}
        · {back ? "R" : "L"}
      </figcaption>
    </figure>
  );
}

/** Splat layers over a full head: the top one wins, the base fills the rest. */
export function Layers({
  base,
  saved,
  items,
  offers,
  bridge,
  blocked,
  running,
  generate,
  run,
}: {
  base: Item;
  /** Layers of the mix being opened again. */
  saved?: Saved[];
  items: Item[];
  offers?: Offer[];
  bridge: Bridge;
  blocked: string;
  running: boolean;
  generate: (engine: string) => void;
  run: (values: object) => void;
}) {
  const [layers, set] = useState<Layer[]>(() =>
      (saved ?? []).map((v) => layer(v.id, v)),
    ),
    [chosen, choose] = useState(0),
    [adding, add] = useState<"" | "list" | "new">(""),
    [engine, setEngine] = useState(""),
    [focus, setFocus] = useState<Part>("head"),
    [figure, setFigure] = useState<Figure>("woman"),
    [turn, setTurn] = useState(30),
    [both, setBoth] = useState(true),
    [keep, setKeep] = useState(false),
    [said, say] = useState(""),
    [over, hover] = useState(false),
    large = useRef<HTMLDialogElement>(null),
    drag = useRef(""),
    rows = useRef<HTMLDivElement>(null);
  const find = (id: string) => items.find((v) => v.id === id),
    offer = (id: string) => offers?.find((o) => o.id === id),
    usable = (l: Layer) => zonesIn(!!offer(l.id)?.full),
    baseFull = !!offer(base.id)?.full,
    now = layers[chosen] as Layer | undefined;
  // un calque en cours de calcul prend le premier résultat nouveau de ce moteur
  useEffect(() => {
    if (!offers) return;
    set((old) =>
      old.map((l) => {
        if (!l.wait) return l;
        const got = offers.find(
          (o) =>
            !o.why &&
            !l.wait!.before.includes(o.id) &&
            find(o.id)?.generation?.moteur === l.wait!.engine,
        );
        return got ? { ...l, id: got.id, wait: undefined } : l;
      }),
    );
  }, [offers]);
  // calcul vu en cours, puis fini sans résultat : il a échoué ou a été arrêté
  useEffect(() => {
    if (running)
      return set((old) =>
        old.map((l) =>
          l.wait && !l.wait.seen
            ? { ...l, wait: { ...l.wait, seen: true } }
            : l,
        ),
      );
    const timer = window.setTimeout(
      () =>
        set((old) =>
          old.map((l) =>
            l.wait?.seen ? { ...l, wait: { ...l.wait, failed: true } } : l,
          ),
        ),
      6000,
    );
    return () => clearTimeout(timer);
  }, [running]);
  const change = (n: number, more: Partial<Layer>) =>
    set((old) => old.map((l, i) => (i === n ? { ...l, ...more } : l)));
  const pick = (zones: string[], to: Part = focus) => {
    if (!now) return;
    change(chosen, {
      zones,
      past: [...now.past.slice(-29), { zones: now.zones, focus }],
    });
    setFocus(to);
  };
  function put(id: string) {
    const why = !offers
      ? "list still loading"
      : id === base.id
        ? "already the base"
        : (offer(id)?.why ??
          (offer(id) ? "" : "not a 3D result of this workspace"));
    hover(false);
    if (why) return say(`${find(id)?.name ?? "This file"} · ${why}`);
    if (layers.length >= 8) return say("Eight layers at most");
    say("");
    set((old) => [layer(id), ...old]);
    choose(0);
    add("");
  }
  function order(key: string, to: number) {
    if (to < 0 || to >= layers.length) return;
    const ids = moved(
      layers.map((l) => l.key),
      key,
      to,
    );
    const open = now?.key;
    set((old) => ids.map((k) => old.find((l) => l.key === k)!));
    choose(open ? ids.indexOf(open) : 0);
  }
  const live = layers.filter((l) => !l.wait && find(l.id)),
    ready = live.filter((l) => l.on && l.zones.length),
    makers = bridge.engines.filter(
      (e) =>
        e.pret &&
        [
          "facelift",
          "orbite360",
          "avatar",
          "match",
          "sapiens1",
          "sharp_natif",
        ].includes(e.cle),
    );
  /** Colour of a zone: in the open layer, or in the whole result. */
  const fill = (l?: Layer) => (key: string) => {
    const top = owner(live, key);
    if (!l)
      return top
        ? colour(find(top.id))
        : zonesIn(baseFull).includes(key)
          ? colour(base)
          : "#2b343f";
    if (!usable(l).includes(key)) return "#2b343f";
    if (!l.zones.includes(key)) return "#5a6778";
    const c = colour(find(l.id));
    return top === l || !l.on ? c : `color-mix(in srgb,${c} 38%,#2a313c)`;
  };
  /** Zone under the pointer; the head of the whole person is one piece. */
  const under = (e: React.SyntheticEvent) => {
    const el = e.target as Element,
      view = el.closest("figure")?.getAttribute("data-view");
    return {
      key: el.getAttribute("data-zone"),
      taken: !!el.getAttribute("data-k"),
      view,
      block:
        view === "person" &&
        partOf(el.getAttribute("data-zone") ?? "b") === "head",
    };
  };
  /** Shows in colour what the next click takes. */
  const glow = (box: Element, keys: string[]) =>
    box
      .querySelectorAll("[data-k]")
      .forEach((p) =>
        p.classList.toggle("hot", keys.includes(p.getAttribute("data-k")!)),
      );
  const views = (l?: Layer, wide = false) => (
    <div
      className="mannequin"
      data-focus={l ? focus : "head"}
      data-wide={wide}
      style={
        {
          "--hot": `color-mix(in srgb,${colour(find(l?.id ?? ""))} 55%,#fff)`,
        } as React.CSSProperties
      }
      onPointerOver={(e) => {
        if (!l || e.pointerType === "touch") return;
        const { key, block } = under(e);
        glow(
          e.currentTarget,
          key
            ? target({ zones: l.zones, focus }, key, usable(l), both, block)
            : [],
        );
      }}
      onPointerLeave={(e) => glow(e.currentTarget, [])}
      onClick={(e) => {
        if (!l) return;
        const { key, block, taken, view } = under(e);
        glow(e.currentTarget, []);
        if (!key) {
          // à côté de la tête : retour à la personne entière, sans rien perdre
          if (view === "head" && !taken) setFocus("body");
          return;
        }
        const next = clicked({ zones: l.zones, focus }, key, usable(l), {
          both,
          keep,
          block,
        });
        pick(next.zones, next.focus);
      }}
    >
      {([true, false] as const).map((zoom) =>
        [false, true].map((back) => (
          <View
            key={"" + zoom + back}
            {...{ figure, back, zoom, turn }}
            fill={fill(l)}
            usable={l ? usable(l) : []}
          />
        )),
      )}
    </div>
  );
  const turner = (
    <div className="mod">
      <button
        aria-pressed={figure === "woman"}
        onClick={() => setFigure("woman")}
      >
        Woman
      </button>
      <button aria-pressed={figure === "man"} onClick={() => setFigure("man")}>
        Man
      </button>
      <label className="force">
        Turn
        <input
          type="range"
          min={-60}
          max={60}
          value={turn}
          onChange={(e) => setTurn(+e.target.value)}
        />
      </label>
    </div>
  );
  const hidden = now
      ? now.zones.filter((k) => {
          const top = owner(live, k);
          return top && top !== now;
        })
      : [],
    all = now ? whole(now.zones, usable(now), focus) : false;
  const editor = (wide: boolean) =>
    now && (
      <>
        {turner}
        {views(now, wide)}
        <small>
          <b>
            {focus === "head" ? "Head" : "Neck"} ·{" "}
            {all ? "all selected" : "zones"}
          </b>{" "}
          {all
            ? "Click a zone to keep only that one."
            : partOf(now.zones[0] ?? "h") !== focus || !now.zones.length
              ? "Click to select all of it."
              : "Click zones to add or remove them."}{" "}
          {focus === "head"
            ? "Click beside the head to go back to the person."
            : "Click the head to open it."}
        </small>
        <div className="chips">
          {shortcuts.map((name) => {
            const set_ = shortcut(name, usable(now));
            return (
              <button
                key={name}
                disabled={!set_.length}
                title={set_.length ? undefined : "Not in this layer"}
                onClick={() =>
                  pick(
                    keep ? [...new Set([...now.zones, ...set_])] : set_,
                    name === "Neck" ? "body" : "head",
                  )
                }
              >
                {name}
              </button>
            );
          })}
          <button onClick={() => pick([])}>Clear</button>
          <button
            disabled={!now.past.length}
            onClick={() => {
              const last = now.past[now.past.length - 1];
              change(chosen, {
                zones: last.zones,
                past: now.past.slice(0, -1),
              });
              setFocus(last.focus);
            }}
          >
            Undo
          </button>
          <button aria-pressed={both} onClick={() => setBoth(!both)}>
            Left + right
          </button>
          <button
            aria-pressed={keep}
            title="Add to the selection instead of starting again"
            onClick={() => setKeep(!keep)}
          >
            Keep selection
          </button>
        </div>
        {hidden.length > 0 && (
          <small>
            Covered by a layer above:{" "}
            {[...new Set(hidden.map(zoneOf))].join(", ")} (
            {[
              ...new Set(
                hidden.map((k) => find(owner(live, k)!.id)?.name ?? "layer"),
              ),
            ].join(", ")}
            )
          </small>
        )}
      </>
    );
  return (
    <section className="layers">
      <div
        className="stack"
        data-over={over}
        onDragOver={(e) => {
          if (!e.dataTransfer.types.includes(DRAG)) return;
          e.preventDefault();
          e.stopPropagation();
          hover(true);
        }}
        onDragLeave={() => hover(false)}
        onDrop={(e) => {
          const id = e.dataTransfer.getData(DRAG);
          if (!id) return;
          e.preventDefault();
          e.stopPropagation();
          put(id);
        }}
      >
        <button
          aria-expanded={!!adding}
          onClick={() => add(adding ? "" : "list")}
        >
          + Add layer
        </button>
        {adding === "list" && (
          <div className="adding">
            <button onClick={() => add("new")}>
              <b>Create new layer…</b>
              <small>choose an engine, computed from the same photo</small>
            </button>
            {[...(offers ?? [])]
              .filter((o) => o.id !== base.id)
              .sort((a, b) => +!!a.why - +!!b.why)
              .map((o) => (
                <button key={o.id} disabled={!!o.why} onClick={() => put(o.id)}>
                  {find(o.id)?.name ?? o.id}
                  <small>
                    {o.why ?? (o.full ? "full head" : "front only")}
                  </small>
                </button>
              ))}
          </div>
        )}
        {adding === "new" && (
          <div className="adding">
            <label>
              Engine
              <select
                value={engine || makers[0]?.cle}
                onChange={(e) => setEngine(e.target.value)}
              >
                {makers.map((e) => (
                  <option key={e.cle} value={e.cle}>
                    {e.nom}
                  </option>
                ))}
              </select>
            </label>
            <button
              className="primary"
              disabled={!!blocked || !makers.length}
              onClick={() => {
                const cle = engine || makers[0].cle;
                generate(cle);
                set((old) => [
                  layer("", {
                    wait: {
                      engine: cle,
                      before: (offers ?? []).map((o) => o.id),
                    },
                  }),
                  ...old,
                ]);
                choose(0);
                add("");
              }}
            >
              Generate and add
            </button>
            {blocked && <small>{blocked}</small>}
          </div>
        )}
        {said && <p role="status">{said}</p>}
        <div ref={rows}>
          {layers.map((l, i) => {
            const v = find(l.id),
              title = l.wait
                ? (engines[l.wait.engine]?.[0] ?? l.wait.engine)
                : (v?.name ?? "Result no longer in the workspace");
            return (
              <div
                className="row"
                key={l.key}
                data-open={i === chosen}
                style={{ borderLeft: `3px solid ${colour(v)}` }}
              >
                <div className="mod">
                  <button
                    className="grip"
                    aria-label={`Move ${title}, position ${i + 1} of ${layers.length}`}
                    title="Drag to change the order (or arrow keys)"
                    onPointerDown={(e) => {
                      e.currentTarget.setPointerCapture(e.pointerId);
                      drag.current = l.key;
                    }}
                    onPointerMove={(e) => {
                      if (drag.current !== l.key) return;
                      const at = Array.from(rows.current!.children)
                        .map((n) => n.getBoundingClientRect())
                        .findIndex((r) => e.clientY < r.bottom);
                      if (at >= 0 && at !== i) order(l.key, at);
                    }}
                    onPointerUp={() => (drag.current = "")}
                    onPointerCancel={() => (drag.current = "")}
                    onKeyDown={(e) => {
                      const step = { ArrowUp: -1, ArrowDown: 1 }[e.key];
                      if (!step) return;
                      e.preventDefault();
                      order(l.key, i + step);
                    }}
                  >
                    <GripVertical />
                  </button>
                  <button
                    role="switch"
                    aria-checked={l.on}
                    aria-label={title}
                    onClick={() => change(i, { on: !l.on })}
                  >
                    {l.on ? "On" : "Off"}
                  </button>
                  <button
                    className="name"
                    aria-pressed={i === chosen}
                    onClick={() => {
                      choose(i);
                      setFocus(partOf(l.zones[0] ?? "h"));
                    }}
                  >
                    {title}
                    <small>
                      {l.wait
                        ? l.wait.failed
                          ? "no result, see the Log; remove this layer"
                          : "computing…"
                        : v
                          ? wording(l.zones, usable(l))
                          : "remove this layer"}
                    </small>
                  </button>
                  <button
                    aria-label={"Remove " + title}
                    title="Remove from the mix (the result is kept)"
                    onClick={() => {
                      set((old) => old.filter((x) => x.key !== l.key));
                      choose((n) => Math.max(0, n > i ? n - 1 : n));
                    }}
                  >
                    <X />
                  </button>
                </div>
              </div>
            );
          })}
        </div>
        <div
          className="row base"
          style={{ borderLeft: `3px solid ${colour(base)}` }}
        >
          Base · {base.name}
          <small>
            {baseFull
              ? "fills every zone left free"
              : "front only: no back of the head unless a layer brings it"}
          </small>
        </div>
      </div>
      {!layers.length && (
        <small>
          Drag a splat result from the left list here, or use Add layer. The top
          layer wins where two layers share a zone.
        </small>
      )}
      {now && !now.wait && find(now.id) && (
        <>
          <h3>
            Zones · {find(now.id)!.name}{" "}
            <Tip title="Zones" about={bridge.help.layer_zones} />
            <button
              className="grip"
              aria-label="Edit zones in a large window"
              title="Larger"
              onClick={() => large.current!.showModal()}
            >
              <Maximize2 />
            </button>
          </h3>
          {editor(false)}
          <dialog ref={large} className="zones">
            <button onClick={() => large.current!.close()}>Close</button>
            {editor(true)}
          </dialog>
          <label>
            Method <Tip title="Method" about={bridge.help.layer_mode} />
            <select
              value={now.mode}
              onChange={(e) => change(chosen, { mode: e.target.value })}
            >
              <option value="replace">Replace with this layer</option>
              <option value="adapt">Move what is below towards it</option>
            </select>
          </label>
          {(
            [
              ...(now.mode === "adapt"
                ? ([
                    ["shape", "Shape", "%", 0, 100, "mix_shape", 100],
                    ["colour", "Colour", "%", 0, 100, "mix_colour", 100],
                  ] as const)
                : []),
              ["blend", "Soft edge", " mm", 1, 40, "layer_blend", 8],
            ] as const
          ).map(([key, title, unit, min, max, help, value]) => (
            <label key={key}>
              {title} · {now[key]}
              {unit}{" "}
              <Tip
                title={title}
                about={bridge.help[help]}
                range={{ value, min, max, unit }}
              />
              <input
                type="range"
                min={min}
                max={max}
                value={now[key]}
                onChange={(e) => change(chosen, { [key]: +e.target.value })}
              />
            </label>
          ))}
          <small>
            Placed by the camera of the photo: every layer comes from the same
            photo.
          </small>
        </>
      )}
      {ready.length > 0 && (
        <details>
          <summary>Who gives what</summary>
          {turner}
          {views()}
        </details>
      )}
      <button
        className="primary"
        disabled={!!blocked || !ready.length}
        onClick={() =>
          run({
            base: base.id,
            layers: ready.map(({ id, zones, mode, shape, colour, blend }) => ({
              id,
              zones,
              mode,
              shape,
              colour,
              blend,
            })),
          })
        }
      >
        Compute the mix · {ready.length} layer{ready.length === 1 ? "" : "s"}
      </button>
      <small>
        {blocked ||
          (ready.length
            ? "The results used stay unchanged. The mix is stored under the base. The first one takes a few minutes: the camera of the photo is measured first."
            : "Turn on at least one layer with a zone.")}
      </small>
    </section>
  );
}

import { useState } from "react";
import { ExternalLink, Star } from "lucide-react";
import { Hint, Tip } from "./Hint";
import type { Item } from "./library";
import type { Bridge, Card, Engine, Values } from "./Native";

export type Inputs = {
  media: string[];
  frames: number;
  parts: string[];
  body?: Values;
  before: boolean;
  after: boolean;
};
export type MediaTools = {
  items: Item[];
  url: (id: string) => string;
  /** Imports files, gives back the new items. */
  upload: (files: File[]) => Promise<Item[]>;
  /** Opens the orbit tool of the photo. */
  orbit?: () => void;
};
const photosOf = (n: Item, frames: number) => (n.kind === "video" ? frames : 1);

/** Extra photos, or a sequence, given to an engine or a fix. */
export function Media({
  main,
  tools,
  value,
  change,
  frames,
  setFrames,
  sequence,
}: {
  main?: Item;
  tools: MediaTools;
  value: string[];
  change: (ids: string[]) => void;
  frames: number;
  setFrames: (n: number) => void;
  sequence: boolean;
}) {
  const [adding, add] = useState(false);
  const usable = tools.items.filter(
      (v) =>
        v.id !== main?.id &&
        (v.kind === "photo" || (sequence && v.kind === "video")),
    ),
    chosen = value.flatMap((id) => usable.find((v) => v.id === id) ?? []),
    free = usable.filter((v) => !value.includes(v.id)),
    total = chosen.reduce((n, v) => n + photosOf(v, frames), main ? 1 : 0);
  const face = (v: Item) =>
    v.kind === "video" && !v.count ? (
      <video muted preload="metadata" src={tools.url(v.id)} />
    ) : (
      <img
        alt=""
        loading="lazy"
        src={tools.url(v.id) + (v.kind === "video" ? "?frame=0" : "")}
      />
    );
  return (
    <fieldset className="media">
      <legend>
        Input media · {total} image{total === 1 ? "" : "s"}
      </legend>
      <div className="trio maps">
        {main && (
          <span className="slot" title={main.name}>
            {face(main)}
            Main photo
          </span>
        )}
        {chosen.map((v) => (
          <button
            type="button"
            key={v.id}
            title={"Remove " + v.name}
            onClick={() => change(value.filter((id) => id !== v.id))}
          >
            {face(v)}
            <small>{v.name}</small>✕
          </button>
        ))}
        <button
          type="button"
          aria-expanded={adding}
          onClick={() => add(!adding)}
        >
          + Add
        </button>
      </div>
      {adding && (
        <>
          <div className="trio maps">
            {free.map((v) => (
              <button
                type="button"
                key={v.id}
                onClick={() => change([...value, v.id])}
              >
                {face(v)}
                <small>{v.name}</small>
              </button>
            ))}
          </div>
          {!free.length && <small>No other image in this workspace.</small>}
          <label className="button">
            Load new images
            <input
              hidden
              type="file"
              multiple
              accept={sequence ? "image/*,video/*" : "image/*"}
              onChange={async (e) => {
                const files = Array.from(e.target.files ?? []);
                e.target.value = "";
                const made = await tools.upload(files);
                change([
                  ...value,
                  ...made
                    .filter(
                      (v) =>
                        v.kind === "photo" || (sequence && v.kind === "video"),
                    )
                    .map((v) => v.id),
                ]);
              }}
            />
          </label>
          {sequence && tools.orbit && (
            <button type="button" onClick={tools.orbit}>
              Create an orbit from this photo
            </button>
          )}
        </>
      )}
      {chosen.some((v) => v.kind === "video") && (
        <label>
          Images taken from each sequence
          <input
            type="number"
            min={2}
            max={100}
            required
            value={frames}
            onChange={(e) => setFrames(+e.target.value)}
          />
        </label>
      )}
    </fieldset>
  );
}
const measures: [string, string, number, number][] = [
  ["stature_cm", "Height (cm)", 50, 250],
  ["masse_kg", "Weight (kg)", 10, 300],
  ["tour_poitrine_cm", "Chest (cm)", 30, 200],
  ["tour_taille_cm", "Waist (cm)", 30, 200],
  ["tour_hanches_cm", "Hips (cm)", 30, 200],
];
/** Settings of one engine: what it builds, its images, its parameters. */
export function EngineForm({
  card,
  engine,
  blocked = "",
  bridge,
  main,
  tools,
  start,
  action,
  run,
}: {
  card: Card;
  /** Missing for GNM and Pixel3DMM, which make a mesh head. */
  engine?: Engine;
  blocked?: string;
  bridge: Bridge;
  main: Item;
  tools: MediaTools;
  start?: NonNullable<Item["generation"]>;
  action: string;
  run: (moteur: string, values: Values, inputs: Inputs) => void;
}) {
  const body = bridge.cards.some((c) => c.cle === card.cle && c.choose),
    scene = bridge.scene.includes(card.cle);
  const params =
    engine?.parametres.filter(
      (p) =>
        p.type !== "chemin" &&
        !engine.fixes.includes(p.cle) &&
        !(p.cle === "photos" && p.choix?.includes("toutes")),
    ) ?? [];
  const old = start?.valeurs;
  const [values, set] = useState<Values>(
      engine
        ? Object.fromEntries(
            params
              .filter((p) => old && p.cle in old)
              .map((p) => [p.cle, old![p.cle]]),
          )
        : { texture: String(old?.texture ?? "2048") },
    ),
    [preset, choose] = useState(""),
    [media, pick] = useState<string[]>(start?.media ?? []),
    [frames, setFrames] = useState(start?.frames ?? 16),
    [parts, keep] = useState<string[]>(
      start?.parts?.length ? start.parts : card.parts,
    ),
    [sizes, measure] = useState<Values>(start?.body ?? { stature_cm: 170 }),
    [before, cutBefore] = useState(!!start?.before),
    [after, cutAfter] = useState(!!start?.after);
  const current = { ...engine?.valeurs, ...values },
    count = media.reduce((n, id) => {
      const v = tools.items.find((i) => i.id === id);
      return n + (v ? photosOf(v, frames) : 0);
    }, 1);
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        const wants = body && parts.includes("body");
        run(
          body ? "gnm" : card.cle,
          !engine
            ? values
            : Object.fromEntries([
                ...params.map((p) => [p.cle, current[p.cle]]),
                ...engine.fixes.map((k) => [k, false]),
              ]),
          {
            media: card.many
              ? media.filter((id) => tools.items.some((v) => v.id === id))
              : [],
            frames,
            parts: body ? parts : [],
            body: wants
              ? {
                  moteur: card.cle,
                  ...(card.cle === "gnm_body"
                    ? Object.fromEntries(
                        measures
                          .filter(([k]) => sizes[k])
                          .map(([k]) => [k, Number(sizes[k])]),
                      )
                    : {}),
                }
              : undefined,
            before: before && !card.whole,
            after: scene && after,
          },
        );
      }}
    >
      {card.repo && (
        <a href={card.repo} target="_blank" rel="noreferrer" className="repo">
          <ExternalLink />
          {card.repo.replace("https://github.com/", "")}
        </a>
      )}
      {card.note && <small>{card.note}</small>}
      {card.choose ? (
        <fieldset>
          <legend>Build</legend>
          {["head", "body"].map((k) => (
            <label key={k} className="check">
              <input
                type="checkbox"
                checked={parts.includes(k)}
                onChange={(e) =>
                  keep(
                    ["head", "body"].filter((p) =>
                      p === k ? e.target.checked : parts.includes(p),
                    ),
                  )
                }
              />
              <span>{k === "head" ? "Head" : "Body"}</span>
            </label>
          ))}
        </fieldset>
      ) : (
        <small>
          Builds · {card.parts.length > 1 ? "head and body, as seen" : "head"}
        </small>
      )}
      {card.many ? (
        <>
          <Media
            main={main}
            tools={tools}
            value={media}
            change={pick}
            frames={frames}
            setFrames={setFrames}
            sequence={card.sequence}
          />
          {count < card.advised && (
            <small role="note">
              Works best with at least {card.advised} images of the same person.
            </small>
          )}
        </>
      ) : (
        <small>Input media · the selected photo only</small>
      )}
      <fieldset>
        <legend>Background</legend>
        <label className="check">
          <input
            type="checkbox"
            disabled={card.whole}
            checked={before && !card.whole}
            onChange={(e) => cutBefore(e.target.checked)}
          />
          <span>
            Remove before generation
            {card.whole && <small>this engine needs the background</small>}
          </span>
          <Tip
            title="Remove before generation"
            about={bridge.help.before}
            range={{ value: false }}
          />
        </label>
        <label className="check">
          <input
            type="checkbox"
            disabled={!scene}
            checked={scene && after}
            onChange={(e) => cutAfter(e.target.checked)}
          />
          <span>
            Remove after generation
            {!scene && <small>this engine keeps the person only</small>}
          </span>
          <Tip
            title="Remove after generation"
            about={bridge.help.after}
            range={{ value: false }}
          />
        </label>
      </fieldset>
      {card.cle === "gnm_body" &&
        parts.includes("body") &&
        measures.map(([k, title, min, max]) => (
          <label key={k}>
            {title}{" "}
            <Tip title={title} about={bridge.help[k]} range={{ min, max }} />
            <input
              type="number"
              min={min}
              max={max}
              step="any"
              required={k === "stature_cm"}
              placeholder="unknown"
              value={String(sizes[k] ?? "")}
              onChange={(e) => measure({ ...sizes, [k]: e.target.value })}
            />
          </label>
        ))}
      {!engine && (
        <label>
          Texture size{" "}
          <Tip
            title="Texture size"
            about={
              card.help.texture ??
              bridge.cards.find((c) => c.cle === "gnm")?.help.texture
            }
            range={{ value: 2048, min: 1024, max: 16384, unit: " px" }}
          />
          <select
            value={String(values.texture)}
            onChange={(e) => set({ texture: e.target.value })}
          >
            {bridge.headOptions.textures.map((n) => (
              <option key={n}>{n}</option>
            ))}
          </select>
        </label>
      )}
      {!!engine?.presets.length && (
        <label>
          Preset
          <select
            value={preset}
            onChange={(e) => {
              choose(e.target.value);
              set(
                engine.presets.find((p) => p.nom === e.target.value)?.valeurs ??
                  {},
              );
            }}
          >
            <option value="">Current settings</option>
            {engine.presets.map((p) => (
              <option key={p.nom}>{p.nom}</option>
            ))}
          </select>
        </label>
      )}
      {params.map((p) => {
        const update = (x: string | boolean | number) => {
          choose("");
          set({ ...values, [p.cle]: x });
        };
        const numeric = ["nombre", "entier"].includes(p.type);
        return (
          <label
            key={p.cle}
            className={p.type === "case" ? "check side" : undefined}
          >
            <span>
              {p.nom}{" "}
              <Tip
                title={p.nom}
                about={
                  card.help[p.cle] ??
                  (p.aide ? { use: p.aide, rec: "" } : undefined)
                }
                range={{
                  value: p.choix
                    ? (p.labels?.[String(engine!.valeurs[p.cle])] ??
                      engine!.valeurs[p.cle])
                    : engine!.valeurs[p.cle],
                  min: p.min,
                  max: p.max,
                }}
              />
            </span>
            {p.choix ? (
              <select
                value={String(current[p.cle])}
                onChange={(e) => update(e.target.value)}
              >
                {p.choix.map((c) => (
                  <option key={c} value={c}>
                    {p.labels?.[String(c)] ?? c}
                  </option>
                ))}
              </select>
            ) : p.type === "case" ? (
              <input
                type="checkbox"
                checked={Boolean(current[p.cle])}
                onChange={(e) => update(e.target.checked)}
              />
            ) : (
              <input
                type={numeric ? "number" : "text"}
                required={numeric}
                min={p.min}
                max={p.max}
                step={p.type === "nombre" ? "any" : 1}
                value={String(current[p.cle] ?? "")}
                onChange={(e) =>
                  update(
                    numeric && e.target.value
                      ? +e.target.value
                      : e.target.value,
                  )
                }
              />
            )}
          </label>
        );
      })}
      <button className="primary" disabled={!!blocked || !parts.length}>
        {action}
      </button>
    </form>
  );
}
export function Favourite({
  name,
  on,
  toggle,
}: {
  name: string;
  on: boolean;
  toggle: () => void;
}) {
  return (
    <button
      type="button"
      className="star"
      aria-pressed={on}
      aria-label={"Favourite " + name}
      title={on ? "Remove from favourites" : "Keep at the top of the list"}
      onClick={(e) => {
        e.preventDefault();
        toggle();
      }}
    >
      <Star />
    </button>
  );
}
/** Favourites first, the rest keeps its order. */
export const starred = <V,>(
  list: V[],
  key: (v: V) => string,
  favourites: string[],
) => [
  ...list.filter((v) => favourites.includes(key(v))),
  ...list.filter((v) => !favourites.includes(key(v))),
];
const outputs = [
  ["mesh", "Mesh"],
  ["gs", "Splats"],
  ["points", "Points"],
] as const;
export function Todo({
  bridge,
  tab,
  output,
}: {
  bridge: Bridge;
  tab: string;
  output?: string;
}) {
  const list = bridge.todo.filter(
    (t) => t.tab === tab && (!output || t.output === output),
  );
  if (!list.length) return null;
  return (
    <details>
      <summary>Not available yet ({list.length})</summary>
      {list.map((t) => (
        <p key={t.nom}>
          {t.nom} · <small>{t.needs}</small>
        </p>
      ))}
    </details>
  );
}
/** Every engine, folded: shown only when a photo is selected. */
export function Engines({
  bridge,
  blocked,
  main,
  tools,
  favourite,
  run,
}: {
  bridge: Bridge;
  blocked: string;
  main: Item;
  tools: MediaTools;
  favourite: (key: string, on: boolean) => void;
  run: (moteur: string, values: Values, inputs: Inputs) => void;
}) {
  const [output, show] = useState<string>("mesh");
  return (
    <>
      <div className="trio">
        {outputs.map(([k, title]) => (
          <button key={k} aria-pressed={output === k} onClick={() => show(k)}>
            {title}
          </button>
        ))}
      </div>
      {starred(
        bridge.cards.filter((c) => c.output === output),
        (c) => c.cle,
        bridge.favourites,
      ).map((c) => (
        <details key={c.cle} name="engine">
          <summary>
            <span>
              {c.nom}{" "}
              <Hint title={c.nom}>
                <p>{c.description}</p>
                {c.note && <p>{c.note}</p>}
                <div>
                  <i>Input</i>{" "}
                  {c.many
                    ? `one photo or more, ${c.advised > 1 ? c.advised + " advised" : "one is enough"}`
                    : "one photo"}
                </div>
              </Hint>
            </span>
            <small>
              {c.parts.length > 1 ? "head + body" : "head"}
              {c.many ? " · several images" : ""}
            </small>
            <Favourite
              name={c.nom}
              on={bridge.favourites.includes(c.cle)}
              toggle={() =>
                favourite(c.cle, !bridge.favourites.includes(c.cle))
              }
            />
          </summary>
          <EngineForm
            blocked={blocked}
            card={c}
            engine={bridge.engines.find((e) => e.cle === c.cle)}
            bridge={bridge}
            main={main}
            tools={tools}
            action={"Generate with " + c.nom}
            run={run}
          />
        </details>
      ))}
      <Todo bridge={bridge} tab="generate" output={output} />
      <small>
        Raw engine output, no fix. Corrections are added afterwards on the
        result, one by one.
      </small>
    </>
  );
}
/** Generated camera move around a photo, saved as a video with its frames. */
export function OrbitForm({
  bridge,
  blocked,
  run,
}: {
  bridge?: Bridge;
  blocked: string;
  run: (values: object) => void;
}) {
  const [v, set] = useState({
    before: 180,
    after: 180,
    size: 768,
    seed: 4,
    steps: 20,
  });
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        run(v);
      }}
    >
      <h3>Orbit</h3>
      <small>
        Turns the camera around the photo. Every other view is generated, so it
        is invented. The result is a video that engines can use as a sequence.
      </small>
      {(
        [
          ["before", "Rotation before the photo"],
          ["after", "Rotation after the photo"],
        ] as const
      ).map(([k, title]) => (
        <label key={k}>
          {title} · {v[k]}°{" "}
          <Tip
            title={title}
            about={bridge?.help["orbit_" + k]}
            range={{ value: 180, min: 0, max: 180, unit: "°" }}
          />
          <input
            type="range"
            min={0}
            max={180}
            step={5}
            value={v[k]}
            onChange={(e) => set({ ...v, [k]: +e.target.value })}
          />
        </label>
      ))}
      <label>
        Resolution{" "}
        <Tip
          title="Resolution"
          about={bridge?.help.orbit_size}
          range={{ value: 768, min: 512, max: 1536, unit: " px" }}
        />
        <select
          value={v.size}
          onChange={(e) => set({ ...v, size: +e.target.value })}
        >
          <option value={512}>512 px</option>
          <option value={768}>768 px (native)</option>
          <option value={1024}>1024 px (enlarged)</option>
          <option value={1536}>1536 px (enlarged)</option>
        </select>
      </label>
      <label>
        Seed{" "}
        <Tip
          title="Seed"
          about={bridge?.help.orbit_seed}
          range={{ value: 4, min: 0 }}
        />
        <input
          type="number"
          min={0}
          required
          value={v.seed}
          onChange={(e) => set({ ...v, seed: +e.target.value })}
        />
      </label>
      <label>
        Steps{" "}
        <Tip
          title="Steps"
          about={bridge?.help.orbit_steps}
          range={{ value: 20, min: 4, max: 50 }}
        />
        <input
          type="number"
          min={4}
          max={50}
          required
          value={v.steps}
          onChange={(e) => set({ ...v, steps: +e.target.value })}
        />
      </label>
      <button
        className="primary"
        disabled={!!blocked || v.before + v.after < 5}
      >
        Create orbit
      </button>
      {blocked && <small>{blocked}</small>}
    </form>
  );
}
type Pair = { kind: string; a: string; b: string };
const recipes: Record<
  string,
  { title: string; a: string; b: string; note: string; zones: string[] }
> = {
  splats: {
    title: "Full head + closer face",
    a: "Full head",
    b: "Face",
    note: "Keeps the full head of A and puts the face of B on it.",
    zones: ["face", "hair"],
  },
  mesh: {
    title: "Two mesh heads",
    a: "Head",
    b: "Second head",
    note: "Same points in both heads: shape and colour can be dosed separately.",
    zones: ["face", "head"],
  },
  corps: {
    title: "Splat head + body",
    a: "Splat head",
    b: "Body",
    note: "Puts the splat head of A on the body made with B.",
    zones: [],
  },
};
const zoneName: Record<string, string> = {
  face: "Face",
  hair: "Face and hair",
  head: "Whole head",
};
/** Two generations of the same photo in, a third one out. */
export function Mixes({
  item,
  items,
  pairs,
  bridge,
  blocked,
  favourite,
  compare,
  run,
}: {
  item: Item;
  items: Item[];
  pairs?: Pair[];
  bridge: Bridge;
  blocked: string;
  favourite: (key: string, on: boolean) => void;
  compare: (item: Item) => void;
  run: (values: object) => void;
}) {
  const [v, set] = useState({
      mode: "replace",
      zone: "face",
      shape: 100,
      colour: 100,
      blend: 20,
    }),
    [other, choose] = useState<Record<string, string>>({});
  const name = (id: string) => items.find((i) => i.id === id)?.name ?? id;
  const slider = (
    key: "shape" | "colour" | "blend",
    title: string,
    unit: string,
    max = 100,
  ) => (
    <label>
      {title} · {v[key]}
      {unit}{" "}
      <Tip
        title={title}
        about={bridge.help["mix_" + key]}
        range={{
          value: key === "blend" ? 20 : 100,
          min: key === "blend" ? 1 : 0,
          max,
          unit,
        }}
      />
      <input
        type="range"
        min={key === "blend" ? 1 : 0}
        max={max}
        value={v[key]}
        onChange={(e) => set({ ...v, [key]: +e.target.value })}
      />
    </label>
  );
  return (
    <>
      {starred(Object.keys(recipes), (k) => "mix:" + k, bridge.favourites).map(
        (kind) => {
          const r = recipes[kind],
            found = (pairs ?? []).filter((p) => p.kind === kind),
            pair = found.find((p) => p.a + p.b === other[kind]) ?? found[0],
            zone = r.zones.includes(v.zone) ? v.zone : "face";
          return (
            <details key={kind} name="mix">
              <summary>
                {r.title}
                <small>
                  {found.length ? `${found.length} possible` : "no match"}
                </small>
                <Favourite
                  name={r.title}
                  on={bridge.favourites.includes("mix:" + kind)}
                  toggle={() =>
                    favourite(
                      "mix:" + kind,
                      !bridge.favourites.includes("mix:" + kind),
                    )
                  }
                />
              </summary>
              <small>{r.note}</small>
              {!pair ? (
                <p>
                  {
                    {
                      splats:
                        "Needs a FaceLift, Orbit 360, FlexAvatar or MATCH head, and a Sapiens2 or SHARP one, from the same photo and focal length.",
                      mesh: "Needs a GNM or Pixel3DMM head and another one from the same photo and focal length.",
                      corps:
                        "Needs a splat head and a body (SAM 3D Body, GNM Body or Anny Body) from the same photo and focal length.",
                    }[kind]
                  }
                </p>
              ) : (
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    run({ ...v, zone, a: pair.a, b: pair.b });
                  }}
                >
                  <fieldset>
                    <legend>Input media</legend>
                    <select
                      aria-label="Pair to mix"
                      value={pair.a + pair.b}
                      onChange={(e) =>
                        choose({ ...other, [kind]: e.target.value })
                      }
                    >
                      {found.map((p) => (
                        <option key={p.a + p.b} value={p.a + p.b}>
                          A {name(p.a)} + B {name(p.b)}
                        </option>
                      ))}
                    </select>
                    <small>
                      A · {r.a} · {name(pair.a)}
                      <br />B · {r.b} · {name(pair.b)}
                    </small>
                  </fieldset>
                  {kind === "splats" && (
                    <label>
                      Method <Tip title="Method" about={bridge.help.mix_mode} />
                      <select
                        value={v.mode}
                        onChange={(e) => set({ ...v, mode: e.target.value })}
                      >
                        <option value="replace">Replace with B</option>
                        <option value="adapt">Move A towards B</option>
                      </select>
                    </label>
                  )}
                  {r.zones.length > 0 && (
                    <label>
                      Zone <Tip title="Zone" about={bridge.help.mix_zone} />
                      <select
                        value={zone}
                        onChange={(e) => set({ ...v, zone: e.target.value })}
                      >
                        {r.zones.map((z) => (
                          <option key={z} value={z}>
                            {zoneName[z]}
                          </option>
                        ))}
                      </select>
                    </label>
                  )}
                  {(kind === "mesh" ||
                    (kind === "splats" && v.mode === "adapt")) && (
                    <>
                      {slider("shape", "Shape of B", "%")}
                      {slider("colour", "Colour of B", "%")}
                    </>
                  )}
                  {kind !== "corps" && slider("blend", "Soft edge", " mm", 40)}
                  <button className="primary" disabled={!!blocked}>
                    Create the mix
                  </button>
                  <small>
                    {blocked ||
                      "A and B stay unchanged. The mix is stored under A. The first mix on a splat head takes a few minutes: its camera is measured first."}
                  </small>
                </form>
              )}
            </details>
          );
        },
      )}
      <Todo bridge={bridge} tab="mix" />
      <h3>Compare side by side</h3>
      {items
        .filter(
          (o) =>
            o.id !== item.id &&
            o.kind === item.kind &&
            (!o.parent ||
              o.version ||
              o.mix ||
              o.generation?.base === o.parent),
        )
        .map((o) => (
          <button key={o.id} onClick={() => compare(o)}>
            {o.name}
          </button>
        ))}
    </>
  );
}

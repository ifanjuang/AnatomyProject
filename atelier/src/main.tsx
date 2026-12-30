import { useGeneration } from "./useGeneration";
import { Transform, identity } from "./Transform";
import { flat } from "./warp";
import { bake } from "./splat";
import { useEffect, useState, useRef } from "react";
import { createRoot } from "react-dom/client";
import { Plus, FolderOpen, ImagePlus, Boxes } from "lucide-react";
import { Library, generated, titled, type Item } from "./library";
import {
  EngineForm,
  Engines,
  Mixes,
  OrbitForm,
  UpscaleForm,
  Todo,
  type Inputs,
  type MediaTools,
} from "./Generate";
import {
  Conversion,
  Diagnostics,
  Earlier,
  read,
  type Bridge,
  type Values,
} from "./Native";
import { Viewer, modes, type Stats } from "./Cloud";
import { Tabs, Recalculate, Modifiers, Recipe } from "./Panel";
import {
  family,
  piece,
  stacked,
  tabOf,
  tabName,
  toggled,
  type Side,
} from "./family";
import { Segment, FuzzPanel, FacePanel } from "./Extras";
import {
  Analyses,
  FocalTest,
  Frame,
  Likeness,
  Tracking,
  type Point,
} from "./Inspect";
import { HairPanel, EyePanel, Maps } from "./Details";
import { plain, type Hair } from "./hair";
import { Layers, type Offer, type Saved } from "./Layers";
import "./style.css";
/** Sans les générations retirées ni ce qui est rangé dessous. */
function shown(all: Item[]) {
  const gone = new Set(all.filter((v) => v.unloaded).map((v) => v.id));
  // un parent est toujours enregistré avant ses enfants
  for (const v of all) if (v.parent && gone.has(v.parent)) gone.add(v.id);
  return titled(all).filter((v) => !gone.has(v.id) && v.kind !== "data");
}
/** Onglets de droite selon l'objet choisi. */
function tabsFor(item: Item) {
  if (item.kind === "mesh") {
    const head = item.head || item.modifier;
    return [
      "Generation",
      "Inspect",
      "Transform",
      "Fix",
      ...(head ? ["Details"] : []),
      "Materials",
      ...(head || item.version ? ["Mix"] : []),
      ...(item.head ? ["Convert"] : []),
      "Export",
    ];
  }
  if (generated(item))
    return [
      "Generation",
      "Inspect",
      "Transform",
      "Fix",
      ...(item.kind === "gs" ? ["Mix"] : []),
      "Export",
    ];
  if (item.kind === "map") return ["Map"];
  if (item.kind === "photo") return ["Inspect", "Modify", "Generate"];
  if (item.kind === "video")
    return item.count ? ["Inspect", "Modify"] : ["Inspect"];
  return ["Definition"];
}
type Catalog = {
  spaces: string[];
  editors?: string[];
  ue?: boolean;
  tools: Record<string, [string, string, string, string]>;
};
async function request(path: string, body?: FormData | object) {
  const response = await fetch(
    "/api" + path,
    body === undefined
      ? {}
      : {
          method: "POST",
          ...(body instanceof FormData
            ? { body }
            : {
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(body),
              }),
        },
  );
  const result = await response.json();
  if (!response.ok)
    throw Error(
      typeof result.detail === "string" ? result.detail : "Incorrect settings",
    );
  return result;
}
function App() {
  const [catalog, update] = useState<Catalog>({ spaces: [], tools: {} }),
    [space, open] = useState(""),
    [all, set] = useState<Item[]>([]),
    [ids, choose] = useState<string[]>([]),
    [status, note] = useState(""),
    [busy, lock] = useState(false);
  const [focal, focus] = useState(50),
    [crop, percent] = useState(75),
    [confirmed, confirmDepth] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const root = "/" + encodeURIComponent(space),
    file = (id: string) => "/api" + root + "/file/" + id;
  const items = shown(all),
    removed = titled(all).filter((v) => v.unloaded);
  const x = items.find((v) => v.id === ids[0]);
  const source = items.find((v) => v.id === (x?.parent ?? x?.source));
  function pick(item: Item, add = false) {
    if (add && x && generated(item) && generated(x)) {
      choose(
        ids.includes(item.id)
          ? ids.length === 2
            ? ids.filter((id) => id !== item.id)
            : ids
          : [ids[0], item.id],
      );
      return;
    }
    choose([item.id]);
    focus(item.focal);
    confirmDepth(false);
  }
  async function task(action: () => Promise<void>) {
    lock(true);
    note("");
    try {
      await action();
    } catch (e) {
      note((e as Error).message);
    } finally {
      lock(false);
    }
  }
  async function load(name: string) {
    const list: Item[] = await request("/" + encodeURIComponent(name));
    open(name);
    set(list);
    choose([]);
    if (list.length) pick(list[0]);
  }
  async function create() {
    const name = prompt("Workspace name")?.trim();
    if (name) {
      await request("/" + encodeURIComponent(name), {});
      update(await request(""));
      await load(name);
    }
  }
  useEffect(() => {
    void task(async () => {
      const c: Catalog = await request("");
      update(c);
      if (c.spaces.length) await load(c.spaces[0]);
    });
  }, []);
  function upload(files: File[]) {
    if (!space || busy) return;
    void task(async () => {
      let list = all;
      for (const f of files) {
        const body = new FormData();
        body.append("file", f);
        try {
          list = await request(root + "/import", body);
        } catch (e) {
          if ((e as Error).message !== "Folder already exists") throw e;
          if (
            !confirm(
              f.name +
                " already exists. OK to create a numbered copy, Cancel to show the existing file.",
            )
          ) {
            const found = list.find(
              (v) =>
                !v.parent &&
                v.name.replace(/\.[^.]+$/, "") ===
                  f.name.replace(/\.[^.]+$/, ""),
            );
            if (found) pick(found);
            continue;
          }
          list = await request(root + "/import?rename=true", body);
        }
        set(list);
        pick(list[list.length - 1]);
      }
    });
  }
  async function run(tool: string) {
    if (!x) return;
    const list: Item[] = await request(root + "/run/" + x.id, {
      tool,
      focal,
      crop,
    });
    set(list);
    pick(list[list.length - 1]);
    note("Result saved");
  }
  const [bridge, connect] = useState<Bridge>(),
    [journal, show] = useState(false),
    [editor, selectEditor] = useState(
      localStorage.getItem("atelier.editor") || "",
    );
  const { job, progress, paused, resume, detach, queue, empty } = useGeneration(
    space,
    busy,
    set,
    note,
  );
  // moteurs et résultats relus seuls : à l'ouverture, au retour sur la page, après un calcul
  const joined = !!bridge;
  useEffect(() => {
    let alive = true;
    const refresh = () =>
      read("/native")
        .then((b: Bridge) => alive && connect(b))
        .catch(() => alive && connect(undefined));
    if (!job || !joined) void refresh();
    const timer = joined ? 0 : window.setInterval(refresh, 5000);
    window.addEventListener("focus", refresh);
    return () => {
      alive = false;
      clearInterval(timer);
      window.removeEventListener("focus", refresh);
    };
  }, [joined, job]);
  function collect(name: string, values?: object) {
    task(async () => {
      const response = await fetch(
        "/api" + root + "/collect/" + encodeURIComponent(name),
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(values ?? null),
        },
      );
      const data = await response.json();
      if (!response.ok) throw Error(data.detail);
      set(data);
      pick(data[all.length]);
    });
  }
  const tools = Object.entries(catalog.tools);
  const media: MediaTools = {
    items: items.filter((v) => v.kind === "photo" || v.kind === "video"),
    url: file,
    upload: async (files) => {
      const made: Item[] = [];
      await task(async () => {
        for (const f of files) {
          const body = new FormData();
          body.append("file", f);
          const list: Item[] = await request(
            root + "/import?rename=true",
            body,
          );
          set(list);
          made.push(list[list.length - 1]);
        }
      });
      return made;
    },
    orbit: x?.kind === "photo" ? () => turn("Modify") : undefined,
  };
  function favourite(key: string, on: boolean) {
    fetch("/native/favourites", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ key, on }),
    })
      .then((r) => r.json())
      .then((favourites) => connect((b) => b && { ...b, favourites }))
      .catch((e) => note(String(e)));
  }
  const [tab, turn] = useState(""),
    [moved, move] = useState<{ id: string; pose: number[]; warp: number[] }>(),
    [bare, strip] = useState(false),
    [mode, render] = useState(modes[0]),
    [stats, measured] = useState<Stats>();
  const baker = useRef<() => Promise<ArrayBuffer>>(null);
  /** Fix actifs d'une tête, avec les pièces qu'ils ajoutent. */
  function mods(id: string) {
    const parts = (parent: string) =>
      items.filter(
        (v) =>
          v.parent === parent &&
          v.kind === "mesh" &&
          !v.modifier &&
          !v.version &&
          !v.generation?.base ===
            !items.find((p) => p.id === parent)?.generation?.base,
      );
    if (!items.find((v) => v.id === id)?.head) return undefined;
    if (bare) return [];
    const own = parts(id).map((v) => v.name);
    // du bas vers le haut : le premier de la liste passe par-dessus
    return stacked(
      items.filter((v) => v.parent === id && v.modifier && v.active),
      bridge?.headOptions.empty ?? [],
    )
      .reverse()
      .map((v) => {
        const kind = family(v.modifier!, bridge?.headOptions.empty ?? []);
        // les cheveux sont une pièce entière, pas une différence avec la tête
        if (v.modifier === "expressions") {
          const mouth = file(v.id),
            data = (name: string) =>
              file(all.find((i) => i.parent === v.id && i.name === name)!.id),
            weights = v.morphs ?? {};
          return {
            force: 100,
            cover: false,
            // closed lips: the teeth would only show through
            parts: Object.values(weights).some(Boolean) ? [mouth] : [],
            face: { list: data("list"), data: data("shapes"), mouth, weights },
          };
        }
        if (piece(v.modifier))
          return {
            force: 100,
            cover: false,
            parts: [file(v.id) + (v.stamp ? "?v=" + v.stamp : "")],
            hair: { ...plain, ...v.hair },
            fine: v.modifier === "poils",
          };
        return {
          url: file(v.id),
          force: v.force ?? 100,
          cover: !!kind,
          parts: parts(v.id)
            .filter(
              (p) =>
                !own.includes(p.name) &&
                !p.name.includes("Tear") &&
                !p.name.startsWith("GNM (Google)"),
            )
            .map((p) => file(p.id)),
        };
      });
  }
  /** Splats : le fix actif s'affiche à la place de la base. */
  const worn = (id: string) =>
    (!bare &&
      items.find(
        (v) => v.parent === id && v.kind === "gs" && v.modifier && v.active,
      )?.id) ||
    id;
  const warping = (id: string) => {
    const item = items.find((v) => v.id === id),
      values =
        current === "Transform" && moved?.id === id ? moved.warp : item?.warp;
    return item?.axis && { axis: item.axis, values: values ?? flat };
  };
  /** Réglage en cours, pas encore appliqué : gardé en changeant d'onglet. */
  const drawn = x && moved?.id === x.id ? moved : undefined;
  const names = x ? tabsFor(x) : [],
    current = names.includes(tab) ? tab : names[0];
  const photo = x?.kind === "photo" ? x : items.find((v) => v.id === x?.source),
    children = items.filter(
      (v) => x && v.parent === x.id && v.group === x.group,
    ),
    maps = children.filter((v) => v.kind === "map"),
    parts = children.filter((v) => v.kind === "mesh");
  const blocked = !bridge
      ? "Compute server not reachable, trying again every 5 seconds."
      : job
        ? "A computation is running, wait for it to finish."
        : "",
    stop = blocked || (photo ? "" : "Source photo not found.");
  const engine = bridge?.engines.find((e) => e.cle === x?.generation?.moteur),
    card = bridge?.cards.find(
      (c) => c.cle === (x?.generation?.body?.moteur ?? x?.generation?.moteur),
    );
  const [pairs, match] = useState<{ kind: string; a: string; b: string }[]>();
  const mixing = current === "Mix" && x ? root + "/mix/" + x.id : "";
  useEffect(() => {
    match(undefined);
    if (mixing)
      request(mixing)
        .then(match)
        .catch((e) => note(String(e.message)));
  }, [mixing, all.length]);
  // pile de calques : la base est ce résultat, ou celle du mélange rouvert
  const under =
      x?.kind === "gs"
        ? x.mix?.kind === "pile"
          ? items.find((v) => v.id === x.mix!.a)
          : x.generation && !x.mix && !x.modifier
            ? x
            : undefined
        : undefined,
    piling = current === "Mix" && under ? root + "/stack/" + under.id : "";
  const [offers, offer] = useState<Offer[]>(),
    [refused, refuse] = useState("");
  useEffect(() => {
    offer(undefined);
    refuse("");
  }, [piling]);
  useEffect(() => {
    if (piling)
      request(piling)
        .then(offer)
        .catch((e) => refuse(String(e.message)));
  }, [piling, all]);
  function side(path: string, values: object) {
    task(async () => {
      const r = await request(root + path, values);
      resume();
      note("Computing · " + r.nom);
    });
  }
  function generate(
    moteur: string,
    valeurs: Values,
    base?: string,
    inputs?: Inputs,
  ) {
    task(async () => {
      const r = await request(root + "/generate/" + photo!.id, {
        moteur,
        valeurs,
        base,
        ...inputs,
        focale: x!.generation?.focale ?? focal,
      });
      resume();
      note("Computing · " + r.nom);
    });
  }
  function unload(item: Item, back = false) {
    task(async () => {
      const list: Item[] = await request(
        root + "/unload/" + item.id + (back ? "?back=true" : ""),
        {},
      );
      set(list);
      const left = shown(list);
      choose((old) => old.filter((id) => left.some((v) => v.id === id)));
      note(
        back
          ? item.name + " back in the workspace"
          : item.name + " unloaded, files kept",
      );
    });
  }
  // tête qui porte les fix : la base brute, même depuis l'un de ses fix
  const holder =
    x?.kind === "gs" && x.generation
      ? x.modifier
        ? (items.find((v) => v.id === x.generation?.base) ?? x)
        : x
      : (x?.head || x?.modifier) &&
          (x.generation?.moteur === "gnm" || x.generation?.moteur === "p3d")
        ? (items.find((v) => v.id === x.generation?.base) ?? x)
        : undefined;
  const upstream = (id: string) => items.find((v) => v.id === id);
  function activate(base: string, ids: string[]) {
    task(async () => {
      set(await request(root + "/active/" + base, { ids }));
      if (x?.id !== base && upstream(base)) pick(upstream(base)!);
    });
  }
  /** Nouvel ordre de la pile, le premier par-dessus. */
  function reorder(base: string, order: string[]) {
    set((old) =>
      old.map((v) =>
        order.includes(v.id) ? { ...v, order: order.indexOf(v.id) } : v,
      ),
    );
    request(root + "/active/" + base, {
      ids: all
        .filter((v) => v.parent === base && v.modifier && v.active)
        .map((v) => v.id),
      order,
    }).catch((e) => note(String(e.message)));
  }
  /** Le curseur bouge l'image tout de suite ; la valeur est gardée quand on le lâche. */
  function force(item: Item, value: number, done: boolean) {
    set((old) =>
      old.map((v) => (v.id === item.id ? { ...v, force: value } : v)),
    );
    if (done)
      request(root + "/active/" + item.parent, {
        ids: all
          .filter((v) => v.parent === item.parent && v.modifier && v.active)
          .map((v) => v.id),
        forces: { [item.id]: value },
      }).catch((e) => note(String(e.message)));
  }
  function finish() {
    task(async () => {
      if (!baker.current) throw Error("Wait for loading to finish");
      note("Creating the final version…");
      const form = new FormData();
      form.append("file", new Blob([await baker.current()]), "version.glb");
      const list: Item[] = await request(root + "/version/" + holder!.id, form);
      set(list);
      pick(list[list.length - 1]);
      note(list[list.length - 1].name + " created, ready to export");
    });
  }
  function comb(item: Item, hair: Hair, done: boolean) {
    set((old) => old.map((v) => (v.id === item.id ? { ...v, hair } : v)));
    if (done)
      request(root + "/hair/" + item.id, hair).catch((e) =>
        note(String(e.message)),
      );
  }
  /** Expression sliders: live, kept when released. */
  function dose(item: Item, weights: Record<string, number>, done: boolean) {
    set((old) =>
      old.map((v) => (v.id === item.id ? { ...v, morphs: weights } : v)),
    );
    if (done)
      request(root + "/morph/" + item.id, { weights }).catch((e) =>
        note(String(e.message)),
      );
  }
  function keepFocal(mm: number) {
    task(async () => {
      set(await request(root + "/focal/" + photo!.id, { focal: mm }));
      focus(mm);
      note("Focal length kept for this photo · " + mm + " mm");
    });
  }
  const [points, place] = useState<Point[]>([]),
    [time, seek] = useState(0),
    [moment, settle] = useState(0),
    [marking, mark] = useState(false);
  useEffect(() => {
    // waits for the end of typing before reading the video
    const timer = window.setTimeout(() => settle(time), 400);
    return () => clearTimeout(timer);
  }, [time]);
  useEffect(() => {
    place([]);
    seek(0);
    mark(false);
  }, [x?.id]);
  const owned = items.filter((v) => v.parent === holder?.id && v.modifier);
  function compute(cles: string[], media: string[] = [], frames = 16) {
    task(async () => {
      await request(root + "/fixes/" + holder!.id, {
        cles,
        media,
        frames,
      });
      resume();
      if (x!.id !== holder!.id) pick(holder!);
    });
  }
  const fuzz = owned.find((v) => v.modifier === "poils"),
    face = owned.find((v) => v.modifier === "expressions");
  const running =
    job?.request?.base && job.request.base === holder?.id
      ? Object.keys(job.request.valeurs ?? {}).find(
          (k) =>
            job.request!.valeurs![k] === true &&
            !holder.generation?.valeurs?.[k],
        )
      : undefined;
  function wear(mod: Item) {
    strip(false);
    activate(
      mod.parent!,
      toggled(
        items.filter((v) => v.parent === mod.parent && v.modifier),
        mod,
        bridge?.headOptions.empty ?? [],
      ),
    );
  }
  function stack(side: Side, children?: React.ReactNode) {
    return (
      <Modifiers
        key={holder!.id + side}
        side={side}
        children={children}
        base={holder!}
        items={items}
        bridge={bridge!}
        running={running}
        progress={progress}
        queue={queue.filter((q) => q.base === holder!.id).map((q) => q.cle)}
        blocked={stop}
        tools={media}
        main={photo}
        bare={bare}
        strip={strip}
        compute={compute}
        activate={(ids) => activate(holder!.id, ids)}
        reorder={(ids) => reorder(holder!.id, ids)}
        force={force}
        finish={() => {
          if (x!.id === holder!.id) finish();
          else {
            pick(holder!);
            note("Head shown with its fixes: press again");
          }
        }}
        together={(v) => generate(holder!.generation!.moteur, v, holder!.id)}
        open={(v) => pick(v)}
        cancel={(cle) => task(() => empty(holder!.id, cle))}
      />
    );
  }
  function deform(item: Item, values: number[], warp: number[]) {
    task(async () => {
      if (item.kind !== "gs") {
        set(await request(root + "/pose/" + item.id, { values, warp }));
        return;
      }
      // le splat affiché : la base, ou son fix actif
      const shown = worn(item.id),
        response = await fetch(file(shown));
      if (!response.ok) throw Error("File unavailable");
      const form = new FormData();
      form.append(
        "file",
        new Blob([
          bake(
            await response.arrayBuffer(),
            values,
            item.axis && { axis: item.axis, values: warp },
          ),
        ]),
        "splat.splat",
      );
      form.append("values", JSON.stringify([...values, ...warp]));
      const list: Item[] = await request(root + "/transform/" + shown, form);
      set(list);
      move(undefined);
      pick(list[list.length - 1]);
      note("Modified splat created, the original is kept");
    });
  }
  const toolbox =
    x?.kind === "photo" &&
    tools
      // the real test, with a 3D render, replaces the old one
      .filter(([id, v]) => v[0] === current && id !== "focus" && id !== "scale")
      .map(([id, [, title]]) => (
        <div key={id}>
          {id === "crop" && (
            <label>
              Area kept · {crop}%
              <input
                type="range"
                min="10"
                max="99"
                value={crop}
                onChange={(e) => percent(+e.target.value)}
              />
            </label>
          )}
          {id === "cloud" && (
            <label>
              <input
                type="checkbox"
                checked={confirmed}
                onChange={(e) => confirmDepth(e.target.checked)}
              />{" "}
              This image already is a grey depth map (light = far, black =
              empty), not a normal photo. The sizes obtained are not metres.
            </label>
          )}
          <button
            disabled={id === "cloud" && !confirmed}
            onClick={() => task(() => run(id))}
          >
            {title}
          </button>
        </div>
      ));
  const download = x && (
      <a href={file(x.id)} download>
        Download {x.kind === "cloud" ? "the PLY" : "the file"}
      </a>
    ),
    assistant = x && (
      <a
        href={"/assistant" + root + "/" + x.id}
        target="_blank"
        rel="noreferrer"
      >
        AI context · read only
      </a>
    );
  return (
    <main
      inert={busy}
      onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => {
        e.preventDefault();
        if (e.dataTransfer.files.length)
          upload(Array.from(e.dataTransfer.files));
      }}
    >
      <header>
        <Boxes />
        <strong>ANATOMY</strong>
        <small>ATELIER</small>
        <button onClick={() => show(true)}>Log</button>
        <span className="spacer" />
        {space && (
          <>
            <FolderOpen />
            <select
              aria-label="Workspace"
              value={space}
              onChange={(e) => task(() => load(e.target.value))}
            >
              {catalog.spaces.map((n) => (
                <option key={n}>{n}</option>
              ))}
            </select>
          </>
        )}
        <button onClick={() => task(create)}>
          <Plus />
          New workspace
        </button>
        {space && (
          <button className="primary" onClick={() => input.current?.click()}>
            <ImagePlus />
            Import
          </button>
        )}
        <input
          hidden
          type="file"
          ref={input}
          multiple
          accept="image/*,video/*"
          onChange={(e) => {
            upload(Array.from(e.target.files ?? []));
            e.target.value = "";
          }}
        />
      </header>
      {journal && <Diagnostics close={() => show(false)} />}
      <div className="layout">
        <Library
          key={space}
          items={items}
          selected={ids}
          pick={(item, add) => {
            // une coiffure se regarde sur sa tête, pas seule
            const worn = piece(item.modifier) && upstream(item.parent!);
            pick(worn || item, !worn && add);
            if (item.modifier)
              turn(tabName[tabOf(item.modifier, bridge) as Side]);
          }}
          unload={unload}
          toggle={wear}
          tabOf={(key) => tabOf(key, bridge)}
          empty={bridge?.headOptions.empty ?? []}
        >
          {removed.length > 0 && (
            <details>
              <summary>Unloaded generations ({removed.length})</summary>
              {removed.map((v) => (
                <div className="mod" key={v.id}>
                  <span>{v.name}</span>
                  <button onClick={() => unload(v, true)}>Put back</button>
                </div>
              ))}
            </details>
          )}
          {space && bridge && (
            <Earlier
              names={bridge.heads.filter(
                (n) => n !== job?.nom && !all.some((v) => v.job === n),
              )}
              disabled={!!job}
              load={collect}
            />
          )}
        </Library>
        <article>
          {!x ? (
            <div className="empty">
              <Boxes size={52} />
              <h1>{space ? "Drop photos or videos" : "3D workshop"}</h1>
              {space ? "or use Import" : "Create a workspace to start"}
            </div>
          ) : (
            <>
              <b>
                {ids
                  .map(
                    (id, i) =>
                      (ids.length === 2 ? "AB"[i] + " · " : "") +
                      items.find((v) => v.id === id)?.name,
                  )
                  .join(" / ")}
              </b>
              {generated(x) ? (
                <>
                  <Viewer
                    mode={
                      x.kind === "mesh" && ids.length === 1 ? mode : undefined
                    }
                    measured={measured}
                    baker={baker}
                    layers={ids.map((id) => ({
                      url: file(worn(id)),
                      pose:
                        (current === "Transform" && moved?.id === id
                          ? moved.pose
                          : items.find((it) => it.id === id)?.pose) ?? identity,
                      warp: warping(id),
                      pivot: current === "Transform" && moved?.id === id,
                      parts: items
                        .filter(
                          (it) =>
                            it.parent === id &&
                            it.kind === "mesh" &&
                            // couche translucide, opaque sans rendu spécial
                            !it.name.includes("Tear") &&
                            // autre version de la tête entière
                            !it.name.startsWith("GNM (Google)") &&
                            it.group === items.find((v) => v.id === id)?.group,
                        )
                        .map((it) => file(it.id)),
                      maps: items
                        .filter(
                          (it) =>
                            it.parent === id &&
                            it.kind === "map" &&
                            it.versions?.length,
                        )
                        .map((it) => ({
                          role: it.name.split(".")[0],
                          url: file(it.id) + "?v=" + it.versions?.length,
                        })),
                      kind: items.find((it) => it.id === id)!.kind,
                      mods: mods(id),
                    }))}
                  />
                  <small>Three.js · rotate, zoom and pan</small>
                </>
              ) : x.kind === "video" ? (
                marking ? (
                  <Frame
                    url={`/api${root}/frame/${x.id}?t=${moment}`}
                    points={points}
                    place={place}
                  />
                ) : (
                  <video
                    controls
                    src={file(x.id)}
                    onPause={(e) =>
                      seek(+e.currentTarget.currentTime.toFixed(2))
                    }
                  />
                )
              ) : (
                <img
                  alt={x.name}
                  src={file(x.id) + "?v=" + (x.versions?.length || 0)}
                />
              )}
            </>
          )}
        </article>
        <section className="inspector">
          {x && ids.length === 1 && (
            <>
              <h3>{x.name}</h3>
              <Tabs names={names} value={current} change={turn} />
              {source && (
                <button onClick={() => pick(source)}>
                  ←{" "}
                  {x.generation?.base && source.id === x.generation.base
                    ? "Raw generation"
                    : "Source"}{" "}
                  · {source.name}
                </button>
              )}
              {current === "Definition" && (
                <>
                  {x.fov && <p>Diagonal field of view · {x.fov}°</p>}
                  {x.settings && (
                    <p>
                      {x.settings.focal} mm, 35 mm equivalent{" "}
                      {x.settings.tool === "crop" &&
                        " · " + x.settings.crop + "%"}
                    </p>
                  )}
                  {download}
                  {assistant}
                </>
              )}
              {current === "Inspect" &&
                bridge &&
                (x.kind === "photo" || x.kind === "video") && (
                  <>
                    {x.kind === "photo" ? (
                      <FocalTest
                        key={x.id + x.focal}
                        item={x}
                        tests={items.filter(
                          (v) => v.parent === x.id && v.tried,
                        )}
                        bridge={bridge}
                        blocked={blocked}
                        run={(v) => side("/inspect/" + x.id, v)}
                        keep={keepFocal}
                        open={(t) => pick(t)}
                      />
                    ) : (
                      <>
                        <button
                          aria-pressed={marking}
                          onClick={() => mark(!marking)}
                        >
                          {marking
                            ? "Back to the video"
                            : "Place points to follow"}
                        </button>
                        {marking && (
                          <Tracking
                            item={x}
                            bridge={bridge}
                            blocked={blocked}
                            points={points}
                            place={place}
                            time={time}
                            seek={seek}
                            run={(v) => side("/inspect/" + x.id, v)}
                          />
                        )}
                      </>
                    )}
                    {x.kind === "photo" && (
                      <Likeness
                        key={"likeness" + x.id}
                        item={x}
                        items={items}
                        bridge={bridge}
                        blocked={blocked}
                        run={(v) => side("/inspect/" + x.id, v)}
                      />
                    )}
                    <Analyses
                      key={x.id}
                      item={x}
                      bridge={bridge}
                      blocked={blocked}
                      run={(v) => side("/inspect/" + x.id, v)}
                    />
                  </>
                )}
              {x.tried && photo === undefined && source?.kind === "photo" && (
                <button
                  onClick={() =>
                    task(async () => {
                      set(
                        await request(root + "/focal/" + source.id, {
                          focal: x.tried,
                        }),
                      );
                      note(
                        "Focal length kept for the photo · " + x.tried + " mm",
                      );
                    })
                  }
                >
                  Use {x.tried} mm for the photo
                </button>
              )}
              {x.track && <TrackTable track={x.track} />}
              {current !== "Generate" && toolbox}
              {current === "Modify" && (
                <UpscaleForm
                  key={"up" + x.id}
                  bridge={bridge}
                  blocked={stop}
                  video={x.kind === "video"}
                  run={(v) => side("/upscale/" + x.id, v)}
                  plain={() =>
                    task(async () => {
                      const list: Item[] = await request(
                        root + "/run/" + x.id,
                        { tool: "scale", focal },
                      );
                      set(list);
                      pick(list[list.length - 1]);
                    })
                  }
                />
              )}
              {current === "Modify" && x.kind === "photo" && (
                <OrbitForm
                  photos={items.filter(
                    (v) => v.kind === "photo" && v.id !== x.id,
                  )}
                  bridge={bridge}
                  blocked={stop}
                  run={(v) => side("/orbit/" + x.id, { ...v, focal })}
                />
              )}
              {current === "Generation" && (x.generation || x.version) && (
                <Recipe item={x} bridge={bridge} />
              )}
              {current === "Generation" &&
                !x.version &&
                !x.mix &&
                !x.modifier &&
                x.generation &&
                (!bridge || !photo ? (
                  <p>{stop}</p>
                ) : card && photo && bridge ? (
                  <>
                    <h3>Generate again with other settings</h3>
                    <EngineForm
                      key={x.id}
                      blocked={blocked}
                      card={card}
                      engine={engine}
                      bridge={bridge}
                      main={photo}
                      tools={media}
                      start={x.generation}
                      action="Generate next to it"
                      run={(moteur, valeurs, inputs) =>
                        generate(moteur, valeurs, undefined, inputs)
                      }
                    />
                    <small>
                      The current object stays. For another engine, select the
                      photo.
                    </small>
                  </>
                ) : (
                  <p>This engine is no longer offered by the compute server.</p>
                ))}
              {current === "Generation" && !x.generation && !x.version && (
                <p>
                  Part or object without recorded settings. To run an engine,
                  select the photo.
                </p>
              )}
              {current === "Generate" &&
                (!bridge ? (
                  <p>{stop}</p>
                ) : (
                  <Engines
                    key={x.id}
                    blocked={stop}
                    bridge={bridge}
                    main={x}
                    tools={media}
                    favourite={favourite}
                    run={(moteur, valeurs, inputs) =>
                      generate(moteur, valeurs, undefined, inputs)
                    }
                  />
                ))}
              {current === "Generate" && (
                <details>
                  <summary>Depth map already made</summary>
                  {toolbox}
                </details>
              )}
              {current === "Inspect" && (
                <>
                  {x.kind === "mesh" && (
                    <label>
                      Display
                      <select
                        value={mode}
                        onChange={(e) => render(e.target.value)}
                      >
                        {modes.map((n) => (
                          <option key={n}>{n}</option>
                        ))}
                      </select>
                    </label>
                  )}
                  {x.kind === "mesh" && !stats && <p>Measuring the mesh…</p>}
                  {x.kind === "mesh" && stats && (
                    <dl>
                      <dt>Vertices</dt>
                      <dd>{stats.vertices.toLocaleString("en")}</dd>
                      <dt>Triangles</dt>
                      <dd>{stats.triangles.toLocaleString("en")}</dd>
                      <dt>Flat triangles</dt>
                      <dd>{stats.flat.toLocaleString("en")}</dd>
                      <dt>Edges around a hole</dt>
                      <dd>{stats.open.toLocaleString("en")}</dd>
                      <dt>UV</dt>
                      <dd>{stats.uv ? "present" : "missing"}</dd>
                      <dt>Size in the file (no unit)</dt>
                      <dd>
                        {stats.size.map((v) => +v.toPrecision(3)).join(" × ")}
                      </dd>
                    </dl>
                  )}
                  {parts.length > 0 && (
                    <>
                      <h3>Parts</h3>
                      {parts.map((p) => (
                        <button key={p.id} onClick={() => pick(p)}>
                          {p.name}
                        </button>
                      ))}
                    </>
                  )}
                  {assistant}
                </>
              )}
              {current === "Transform" && (
                <Transform
                  key={x.id + "pose"}
                  pose={drawn?.pose ?? x.pose ?? identity}
                  warp={drawn?.warp ?? x.warp ?? flat}
                  axis={x.axis}
                  find={
                    x.kind === "gs" || (x.head && x.native)
                      ? () =>
                          task(async () => {
                            await request(root + "/axis/" + x.id, {});
                            set(await request(root));
                            move({
                              id: x.id,
                              pose: x.pose ?? identity,
                              warp: x.warp ?? flat,
                            });
                          })
                      : undefined
                  }
                  splat={x.kind === "gs"}
                  live={(pose, warp) => move({ id: x.id, pose, warp })}
                  apply={(values, warp) => deform(x, values, warp)}
                />
              )}
              {current === "Fix" && (
                <>
                  {bridge && holder ? (
                    <>
                      {stack(
                        "fix",
                        <Segment
                          bridge={bridge}
                          mesh={holder.kind === "mesh"}
                          compute={(key) => {
                            const made = owned.find((v) => v.modifier === key);
                            if (!made) compute([key]);
                            else if (!made.active) wear(made);
                          }}
                        />,
                      )}
                      {holder.kind === "gs" && !holder.mix && (
                        <>
                          <h3>Engine fixes · {engine?.nom ?? holder.engine}</h3>
                          <small>
                            For this engine only, computed again from the photo.
                            The result is another generation, stored below.
                          </small>
                          <Recalculate
                            key={holder.id}
                            item={holder}
                            bridge={bridge}
                            tab="fix"
                            blocked={stop}
                            run={(v) =>
                              generate(holder.generation!.moteur, v, holder.id)
                            }
                          />
                        </>
                      )}
                    </>
                  ) : x.version ? (
                    <>
                      <Recipe item={x} />
                      <p>
                        To change the fixes, go back to the raw head and create
                        another version.
                      </p>
                    </>
                  ) : x.mix ? (
                    <Recipe item={x} />
                  ) : bridge ? (
                    <Recalculate
                      key={x.id}
                      item={x}
                      bridge={bridge}
                      tab="fix"
                      blocked={stop}
                      run={(v) => generate(x.generation!.moteur, v, x.id)}
                    />
                  ) : (
                    <p>{blocked}</p>
                  )}
                  {bridge && <Todo bridge={bridge} tab="fix" output={x.kind} />}
                </>
              )}
              {current === "Mix" && x.kind === "gs" && bridge && (
                <>
                  <h3>Layers</h3>
                  {under && !refused ? (
                    <Layers
                      key={x.id + (offers ? "" : "?")}
                      base={under}
                      saved={x.mix?.layers as Saved[] | undefined}
                      items={items}
                      offers={offers}
                      bridge={bridge}
                      blocked={stop}
                      running={!!job}
                      generate={(engine) => generate(engine, {})}
                      run={(v) => side("/stack", v)}
                    />
                  ) : (
                    <p>
                      {refused ||
                        "Open a raw splat result, or a mix made of layers."}
                    </p>
                  )}
                  <h3>Other mixes</h3>
                </>
              )}
              {current === "Mix" && bridge && (
                <Mixes
                  key={x.id}
                  item={x}
                  items={items}
                  pairs={pairs}
                  bridge={bridge}
                  blocked={stop}
                  favourite={favourite}
                  compare={(o) => pick(o, true)}
                  run={(v) => side("/mix", v)}
                />
              )}
              {current === "Details" &&
                (bridge && holder ? (
                  stack(
                    "details",
                    <>
                      <HairPanel
                        help={bridge.help}
                        worn={owned.find(
                          (v) => v.active && v.modifier!.startsWith("cheveux_"),
                        )}
                        owned={owned}
                        compute={(key) => compute([key])}
                        wear={wear}
                        adjust={comb}
                        groom={(v) => "/api" + root + "/groom/" + v.id}
                      />
                      <FuzzPanel
                        bridge={bridge}
                        made={fuzz}
                        length={items.find(
                          (v) =>
                            v.parent === fuzz?.id && v.name === "Hair length",
                        )}
                        busy={!!blocked}
                        compute={() => compute(["poils"])}
                        adjust={comb}
                        open={(m) => pick(m)}
                        regrow={() =>
                          task(async () => {
                            set(await request(root + "/fuzz/" + fuzz!.id, {}));
                            note("Fine hair computed again");
                          })
                        }
                      />
                      <FacePanel
                        made={face}
                        list={
                          face &&
                          file(
                            all.find(
                              (v) => v.parent === face.id && v.name === "list",
                            )!.id,
                          )
                        }
                        compute={() => compute(["expressions"])}
                        dose={dose}
                      />
                      <h3>Eyes and facial hair</h3>
                      {holder.generation?.moteur === "gnm" && (
                        <EyePanel
                          help={bridge.help}
                          compute={(key) => {
                            const made = owned.find((v) => v.modifier === key);
                            if (!made) compute([key]);
                            else if (!made.active) wear(made);
                          }}
                        />
                      )}
                    </>,
                  )
                ) : (
                  <p>
                    {blocked ||
                      "Hair, eyes and lashes are computed on a GNM or Pixel3DMM head generated in this workspace."}
                  </p>
                ))}
              {current === "Materials" && (
                <>
                  <Maps maps={maps} url={file} open={(m) => pick(m)} />
                  {bridge && holder && stack("materiaux")}
                </>
              )}
              {current === "Convert" &&
                (x.head ? (
                  <Conversion item={x} run={(v) => collect(x.native!, v)} />
                ) : (
                  <p>
                    Only the main mesh of the head can be converted, not its
                    parts nor a result already converted.
                  </p>
                ))}
              {["Export", "Map"].includes(current) && (
                <>
                  {download}
                  {maps.map((m) => (
                    <a key={m.id} href={file(m.id)} download>
                      Download {m.name}
                    </a>
                  ))}
                  {x.kind === "mesh" && (
                    <small>
                      {x.version
                        ? "Contains the fixes of this version."
                        : "Original file, without the fixes. To export them: Fix tab, Create the final version."}
                    </small>
                  )}
                  {x.kind === "mesh" && catalog.ue && (
                    <button
                      onClick={() =>
                        task(async () => {
                          await request(root + "/open/" + x.id, {});
                        })
                      }
                    >
                      Preview in UE5
                    </button>
                  )}
                </>
              )}
              {x.kind === "map" && (
                <>
                  <label>
                    Replace the map
                    <input
                      type="file"
                      accept="image/png,image/jpeg"
                      onChange={(e) => {
                        const f = e.target.files?.[0];
                        if (!f) return;
                        const form = new FormData();
                        form.append("file", f);
                        e.target.value = "";
                        task(async () =>
                          set(await request(root + "/replace/" + x.id, form)),
                        );
                      }}
                    />
                  </label>
                  {!!x.versions?.length && (
                    <button
                      onClick={() =>
                        task(async () =>
                          set(await request(root + "/restore/" + x.id, {})),
                        )
                      }
                    >
                      Previous version
                    </button>
                  )}
                  {catalog.editors?.length ? (
                    <>
                      <label>
                        Editor
                        <select
                          value={editor}
                          onChange={(e) => {
                            selectEditor(e.target.value);
                            localStorage.setItem(
                              "atelier.editor",
                              e.target.value,
                            );
                          }}
                        >
                          <option value="">Choose…</option>
                          {catalog.editors.map((n) => (
                            <option key={n}>{n}</option>
                          ))}
                        </select>
                      </label>
                      <button
                        disabled={!catalog.editors.includes(editor)}
                        onClick={() =>
                          task(async () => {
                            const r = await request(
                              root +
                                "/open/" +
                                x.id +
                                "?editor=" +
                                encodeURIComponent(editor),
                              {},
                            );
                            note(
                              "Copy in Exports/" +
                                r.file +
                                " · import it again after editing",
                            );
                          })
                        }
                      >
                        Edit a copy
                      </button>
                    </>
                  ) : (
                    <small>
                      Set ANATOMY_EDITORS to edit in another program.
                    </small>
                  )}
                </>
              )}
            </>
          )}
          {ids.length === 2 && (
            <>
              <h3>Comparison</h3>
              <p style={{ color: "#80afff" }}>A · Blue (except splats)</p>
              <p style={{ color: "#ff9898" }}>B · Red (except splats)</p>
              Relative positions, not aligned
            </>
          )}
        </section>
      </div>
      <footer role="status">
        {job && (
          <span>
            {job.space} · {job.nom}
          </span>
        )}
        {progress && <span>{progress}</span>}
        {paused && <button onClick={resume}>Try again</button>}
        {paused && job && <button onClick={detach}>Stop tracking</button>}
        {busy
          ? "Working…"
          : status ||
            (space
              ? "Saved automatically · " + items.length + " items"
              : "Local")}
      </footer>
    </main>
  );
}
/** What the tracking measured, point by point. */
function TrackTable({ track }: { track: NonNullable<Item["track"]> }) {
  return (
    <>
      <dl>
        {Object.entries(track.points).map(([name, p]) => (
          <div key={name} style={{ display: "contents" }}>
            <dt>
              {name}
              {p.lost ? ` · lost on ${p.lost}` : ""}
            </dt>
            <dd>
              {p.range ?? "–"} {track.unit}
            </dd>
          </div>
        ))}
      </dl>
      <small>
        Vertical range{track.reference ? " relative to " + track.reference : ""}{" "}
        over {track.images} images at {track.fps} per second. Camera{" "}
        {track.camera_fixed === null
          ? "not checked"
          : track.camera_fixed
            ? "fixed"
            : "moving, compensated when asked"}
        . Estimated from the image, not validated.
      </small>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);

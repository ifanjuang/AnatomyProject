import { useGeneration } from "./useGeneration";
import { Fix, identity } from "./Fix";
import { flat } from "./warp";
import { bake } from "./splat";
import { useEffect, useState, useRef } from "react";
import { createRoot } from "react-dom/client";
import { Plus, FolderOpen, ImagePlus, Boxes } from "lucide-react";
import { Library, generated, titled, type Item } from "./library";
import {
  Engines,
  EngineForm,
  Conversion,
  Diagnostics,
  Earlier,
  read,
  type Bridge,
  type Values,
} from "./Native";
import { Viewer, modes, type Stats } from "./Cloud";
import { Tabs, Recalculate, Modifiers, Recipe } from "./Panel";
import { family, tabOf, tabName, toggled, type Side } from "./family";
import { HairPanel, EyePanel, Maps } from "./Details";
import { plain, type Hair } from "./hair";
import "./style.css";
/** Sans les générations retirées ni ce qui est rangé dessous. */
function shown(all: Item[]) {
  const gone = new Set(all.filter((v) => v.unloaded).map((v) => v.id));
  // un parent est toujours enregistré avant ses enfants
  for (const v of all) if (v.parent && gone.has(v.parent)) gone.add(v.id);
  return titled(all).filter((v) => !gone.has(v.id));
}
/** Onglets de droite selon l'objet choisi. */
function tabsFor(item: Item) {
  if (item.kind === "mesh") {
    const head = item.head || item.modifier;
    return [
      "Génération",
      "Inspect",
      "Fix",
      ...(head ? ["Détails"] : []),
      "Matériaux",
      ...(head || item.version ? ["Mix"] : []),
      ...(item.head ? ["Convert"] : []),
      "Export",
    ];
  }
  if (generated(item)) return ["Génération", "Inspect", "Fix", "Export"];
  if (item.kind === "map") return ["Carte"];
  if (item.kind === "photo")
    return ["Définition", "Modifier", "Analyser", "Générer"];
  return ["Définition"];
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
      typeof result.detail === "string"
        ? result.detail
        : "Paramètres incorrects",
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
    const name = prompt("Nom du workspace")?.trim();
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
          if ((e as Error).message !== "Dossier déjà présent") throw e;
          if (
            !confirm(
              f.name +
                " existe déjà. OK pour créer une copie numérotée, Annuler pour afficher le fichier existant.",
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
    note("Résultat enregistré");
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
    if (!job) void refresh();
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
    return items
      .filter((v) => v.parent === id && v.modifier && v.active)
      .map((v) => {
        const kind = family(v.modifier!, bridge?.headOptions.empty ?? []);
        // les cheveux sont une pièce entière, pas une différence avec la tête
        if (kind === "cheveux")
          return {
            force: 100,
            cover: false,
            parts: [file(v.id)],
            hair: { ...plain, ...v.hair },
          };
        return {
          url: file(v.id),
          force: v.force ?? 100,
          cover: !!kind,
          parts: parts(v.id)
            .filter(
              (p) =>
                !own.includes(p.name) &&
                !p.name.includes("larme") &&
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
      values = current === "Fix" && moved?.id === id ? moved.warp : item?.warp;
    return item?.axis && { axis: item.axis, values: values ?? flat };
  };
  const names = x ? tabsFor(x) : [],
    current = names.includes(tab) ? tab : names[0];
  const photo = x?.kind === "photo" ? x : items.find((v) => v.id === x?.source),
    children = items.filter(
      (v) => x && v.parent === x.id && v.group === x.group,
    ),
    maps = children.filter((v) => v.kind === "map"),
    parts = children.filter((v) => v.kind === "mesh"),
    others = items.filter(
      (v) =>
        v.kind === "mesh" &&
        v.id !== x?.id &&
        (!v.parent || v.version || v.generation?.base === v.parent),
    );
  const blocked = !bridge
      ? "Serveur de calcul non joint, nouvel essai automatique toutes les 5 secondes."
      : job
        ? "Un calcul est en cours, attendre sa fin."
        : "",
    stop = blocked || (photo ? "" : "Photo source introuvable.");
  const engine = bridge?.engines.find((e) => e.cle === x?.generation?.moteur);
  function generate(moteur: string, valeurs: Values, base?: string) {
    task(async () => {
      const r = await request(root + "/generate/" + photo!.id, {
        moteur,
        valeurs,
        base,
        focale: x!.generation?.focale ?? focal,
      });
      resume();
      note("Calcul · " + r.nom);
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
          ? item.name + " remis dans le workspace"
          : item.name + " retiré, fichiers gardés",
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
      if (!baker.current) throw Error("Attendre la fin du chargement");
      note("Création de la version finale…");
      const form = new FormData();
      form.append("file", new Blob([await baker.current()]), "version.glb");
      const list: Item[] = await request(root + "/version/" + holder!.id, form);
      set(list);
      pick(list[list.length - 1]);
      note(list[list.length - 1].name + " créée, à exporter");
    });
  }
  function comb(item: Item, hair: Hair, done: boolean) {
    set((old) => old.map((v) => (v.id === item.id ? { ...v, hair } : v)));
    if (done)
      request(root + "/hair/" + item.id, hair).catch((e) =>
        note(String(e.message)),
      );
  }
  const owned = items.filter((v) => v.parent === holder?.id && v.modifier);
  function compute(cles: string[]) {
    task(async () => {
      await request(root + "/fixes/" + holder!.id, { cles });
      resume();
      if (x!.id !== holder!.id) pick(holder!);
    });
  }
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
        bare={bare}
        strip={strip}
        compute={compute}
        activate={(ids) => activate(holder!.id, ids)}
        force={force}
        finish={() => {
          if (x!.id === holder!.id) finish();
          else {
            pick(holder!);
            note("Tête affichée avec ses fix : appuyer à nouveau");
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
      if (!response.ok) throw Error("Fichier indisponible");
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
      note("Splat modifié créé, l’original est conservé");
    });
  }
  const toolbox =
    x?.kind === "photo" &&
    tools
      .filter(([, v]) => v[0] === current)
      .map(([id, [, title]]) => (
        <div key={id}>
          {id === "crop" && (
            <label>
              Zone conservée · {crop} %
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
              Cette image est déjà une carte de profondeur en gris (clair =
              loin, noir = vide), pas une photo normale. Les tailles obtenues ne
              sont pas des mètres.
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
        Télécharger {x.kind === "cloud" ? "le PLY" : "le fichier"}
      </a>
    ),
    assistant = x && (
      <a
        href={"/assistant" + root + "/" + x.id}
        target="_blank"
        rel="noreferrer"
      >
        Contexte IA · lecture seule
      </a>
    );
  return (
    <main
      inert={busy}
      onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => {
        e.preventDefault();
        upload(Array.from(e.dataTransfer.files));
      }}
    >
      <header>
        <Boxes />
        <strong>ANATOMY</strong>
        <small>ATELIER</small>
        <button onClick={() => show(true)}>Journal</button>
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
          Nouveau workspace
        </button>
        {space && (
          <button className="primary" onClick={() => input.current?.click()}>
            <ImagePlus />
            Importer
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
            const worn =
              item.modifier?.startsWith("cheveux_") && upstream(item.parent!);
            pick(worn || item, !worn && add);
            if (item.modifier)
              turn(tabName[tabOf(item.modifier, bridge) as Side]);
          }}
          unload={unload}
          toggle={wear}
          tabOf={(key) => tabOf(key, bridge)}
        >
          {removed.length > 0 && (
            <details>
              <summary>Générations retirées ({removed.length})</summary>
              {removed.map((v) => (
                <div className="mod" key={v.id}>
                  <span>{v.name}</span>
                  <button onClick={() => unload(v, true)}>Remettre</button>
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
              <h1>{space ? "Déposez des photos ou vidéos" : "Atelier 3D"}</h1>
              {space
                ? "ou utilisez Importer"
                : "Créez un workspace pour commencer"}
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
                        (current === "Fix" && moved?.id === id
                          ? moved.pose
                          : items.find((it) => it.id === id)?.pose) ?? identity,
                      warp: warping(id),
                      pivot: current === "Fix" && moved?.id === id,
                      parts: items
                        .filter(
                          (it) =>
                            it.parent === id &&
                            it.kind === "mesh" &&
                            // couche translucide, opaque sans rendu spécial
                            !it.name.includes("larme") &&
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
                  <small>Three.js · rotation, zoom et déplacement</small>
                </>
              ) : x.kind === "video" ? (
                <video controls src={file(x.id)} />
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
                    ? "Génération de base"
                    : "Source"}{" "}
                  · {source.name}
                </button>
              )}
              {current === "Définition" && (
                <>
                  {x.fov && <p>Champ diagonal · {x.fov}°</p>}
                  {x.settings && (
                    <p>
                      {x.settings.focal} mm équiv. 35 mm{" "}
                      {x.settings.tool === "crop" &&
                        " · " + x.settings.crop + " %"}
                    </p>
                  )}
                  {x.kind === "photo" && (
                    <label>
                      Focale équiv. 35 mm · hypothèse
                      <input
                        type="number"
                        min={1}
                        max={2000}
                        value={focal}
                        onChange={(e) => focus(+e.target.value)}
                      />
                    </label>
                  )}
                  {download}
                  {assistant}
                </>
              )}
              {current !== "Générer" && toolbox}
              {current === "Génération" && (x.generation || x.version) && (
                <Recipe item={x} bridge={bridge} />
              )}
              {current === "Génération" &&
                !x.version &&
                !x.modifier &&
                x.generation &&
                (stop ? (
                  <p>{stop}</p>
                ) : engine || ["gnm", "p3d"].includes(x.generation.moteur) ? (
                  <>
                    <h3>Refaire avec d’autres réglages</h3>
                    <EngineForm
                      key={x.id}
                      id={x.generation.moteur}
                      engine={engine}
                      textures={bridge!.headOptions.textures}
                      start={x.generation.valeurs}
                      action="Générer à côté"
                      run={(moteur, valeurs) => generate(moteur, valeurs)}
                    />
                    <small>
                      L’objet actuel reste en place. Pour un autre moteur,
                      sélectionner la photo.
                    </small>
                  </>
                ) : (
                  <p>Ce moteur n’est plus proposé par le serveur de calcul.</p>
                ))}
              {current === "Génération" && !x.generation && !x.version && (
                <p>
                  Pièce ou objet sans réglages de génération enregistrés. Pour
                  lancer un moteur, sélectionner la photo.
                </p>
              )}
              {current === "Générer" &&
                (stop ? (
                  <p>{stop}</p>
                ) : (
                  <Engines
                    key={x.id}
                    bridge={bridge!}
                    run={(moteur, valeurs) => generate(moteur, valeurs)}
                  />
                ))}
              {current === "Générer" && (
                <details>
                  <summary>Carte de profondeur déjà faite</summary>
                  {toolbox}
                </details>
              )}
              {current === "Inspect" && (
                <>
                  {x.kind === "mesh" && (
                    <label>
                      Affichage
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
                  {x.kind === "mesh" && !stats && <p>Mesure du maillage…</p>}
                  {x.kind === "mesh" && stats && (
                    <dl>
                      <dt>Sommets</dt>
                      <dd>{stats.vertices.toLocaleString("fr")}</dd>
                      <dt>Triangles</dt>
                      <dd>{stats.triangles.toLocaleString("fr")}</dd>
                      <dt>Triangles aplatis</dt>
                      <dd>{stats.flat.toLocaleString("fr")}</dd>
                      <dt>Arêtes au bord d’un trou</dt>
                      <dd>{stats.open.toLocaleString("fr")}</dd>
                      <dt>UV</dt>
                      <dd>{stats.uv ? "présentes" : "absentes"}</dd>
                      <dt>Taille du fichier (sans unité)</dt>
                      <dd>
                        {stats.size
                          .map((v) => +v.toPrecision(3))
                          .join(" × ")
                          .replaceAll(".", ",")}
                      </dd>
                    </dl>
                  )}
                  {parts.length > 0 && (
                    <>
                      <h3>Pièces</h3>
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
              {current === "Fix" && (
                <>
                  {bridge && holder ? (
                    <>
                      {stack("fix")}
                      {holder.kind === "gs" && (
                        <>
                          <h3>
                            Fix du moteur · {engine?.nom ?? holder.engine}
                          </h3>
                          <small>
                            Propres à ce moteur, refaits depuis la photo. Le
                            résultat est une autre génération, rangée dessous.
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
                        Pour changer les fix, revenir à la tête de base et créer
                        une autre version.
                      </p>
                    </>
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
                  <Fix
                    key={x.id + "pose"}
                    pose={x.pose ?? identity}
                    warp={x.warp ?? flat}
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
                </>
              )}
              {current === "Mix" && (
                <>
                  <p>
                    Le mélange de deux maillages n’est pas encore raccordé ici.
                    La comparaison côte à côte, elle, fonctionne :
                  </p>
                  {others.map((o) => (
                    <button key={o.id} onClick={() => pick(o, true)}>
                      Comparer avec {o.name} · {o.engine}
                    </button>
                  ))}
                  {!others.length && (
                    <p>Aucun autre maillage dans le projet.</p>
                  )}
                </>
              )}
              {current === "Détails" &&
                (bridge && holder ? (
                  stack(
                    "details",
                    <>
                      <HairPanel
                        worn={owned.find(
                          (v) => v.active && v.modifier!.startsWith("cheveux_"),
                        )}
                        owned={owned}
                        compute={(key) => compute([key])}
                        wear={wear}
                        adjust={comb}
                        groom={(v) => "/api" + root + "/groom/" + v.id}
                      />
                      <h3>Yeux et poils</h3>
                      {holder.generation?.moteur === "gnm" && (
                        <EyePanel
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
                      "Cheveux, yeux et cils se calculent sur une tête GNM ou Pixel3DMM générée dans ce workspace."}
                  </p>
                ))}
              {current === "Matériaux" && (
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
                    Seul le maillage principal de la tête se convertit, pas ses
                    pièces ni un résultat déjà converti.
                  </p>
                ))}
              {["Export", "Carte"].includes(current) && (
                <>
                  {download}
                  {maps.map((m) => (
                    <a key={m.id} href={file(m.id)} download>
                      Télécharger {m.name}
                    </a>
                  ))}
                  {x.kind === "mesh" && (
                    <small>
                      {x.version
                        ? "Contient les fix de cette version."
                        : "Fichier d’origine, sans les fix. Pour les exporter : onglet Fix, Créer la version finale."}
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
                      Preview UE5
                    </button>
                  )}
                </>
              )}
              {x.kind === "map" && (
                <>
                  <label>
                    Remplacer la carte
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
                      Version précédente
                    </button>
                  )}
                  {catalog.editors?.length ? (
                    <>
                      <label>
                        Éditeur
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
                          <option value="">Choisir…</option>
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
                              "Copie dans Exports/" +
                                r.file +
                                " · réimporter après édition",
                            );
                          })
                        }
                      >
                        Éditer une copie
                      </button>
                    </>
                  ) : (
                    <small>
                      Configurer ANATOMY_EDITORS pour l’édition externe.
                    </small>
                  )}
                </>
              )}
            </>
          )}
          {ids.length === 2 && (
            <>
              <h3>Comparaison</h3>
              <p style={{ color: "#80afff" }}>A · Bleu (hors GS)</p>
              <p style={{ color: "#ff9898" }}>B · Rouge (hors GS)</p>Repères
              relatifs, sans recalage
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
        {paused && <button onClick={resume}>Réessayer</button>}
        {paused && job && <button onClick={detach}>Retirer le suivi</button>}
        {busy
          ? "Traitement…"
          : status ||
            (space
              ? "Enregistrement automatique · " + items.length + " éléments"
              : "Local")}
      </footer>
    </main>
  );
}
createRoot(document.getElementById("root")!).render(<App />);

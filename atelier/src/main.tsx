import { Fix, identity } from "./Fix";
import { useEffect, useState, useRef } from "react";
import { createRoot } from "react-dom/client";
import { Plus, FolderOpen, ImagePlus, Boxes } from "lucide-react";
import { Library, generated, type Item } from "./library";
import { Generate, Conversion, Diagnostics, read, type Bridge } from "./Native";
import { Viewer } from "./Cloud";
import "./style.css";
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
    [items, set] = useState<Item[]>([]),
    [ids, choose] = useState<string[]>([]),
    [status, note] = useState(""),
    [busy, lock] = useState(false);
  const [focal, focus] = useState(50),
    [crop, percent] = useState(75),
    [confirmed, confirmDepth] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const root = "/" + encodeURIComponent(space),
    file = (id: string) => "/api" + root + "/file/" + id;
  const x = items.find((v) => v.id === ids[0]);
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
      let list = items;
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
    [head, selectHead] = useState(""),
    [editor, selectEditor] = useState(
      localStorage.getItem("atelier.editor") || "",
    );
  const [job, track] = useState("");
  async function refresh() {
    const b: Bridge = await read("/native");
    connect(b);
    selectHead(b.heads[0] || "");
  }
  useEffect(() => {
    refresh().catch(() => connect(undefined));
  }, []);
  useEffect(() => {
    if (!job) return;
    const timer = setInterval(async () => {
      try {
        const state = await read("/native/state");
        if (state.nom !== job || state.fini) {
          clearInterval(timer);
          track("");
          if (state.nom !== job || state.code !== 0) {
            note("Vérifiez le journal Atelier · " + job);
            return;
          }
          await refresh();
          selectHead(job);
          note("Calcul terminé · charger " + job);
        } else note(job + " · " + state.secondes + " s");
      } catch (e) {
        track("");
        note(String(e));
      }
    }, 2500);
    return () => clearInterval(timer);
  }, [job]);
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
      pick(data[items.length]);
    });
  }
  const tools = Object.entries(catalog.tools);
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
        <button onClick={() => task(refresh)}>Actualiser Atelier</button>
        {space && bridge && bridge.heads.length > 0 && (
          <>
            <select
              aria-label="Résultat Atelier"
              value={head}
              onChange={(e) => selectHead(e.target.value)}
            >
              {bridge.heads.map((n) => (
                <option key={n}>{n}</option>
              ))}
            </select>
            <button disabled={!!job} onClick={() => collect(head)}>
              Charger la scène
            </button>
          </>
        )}
        <a href="http://127.0.0.1:8780/" target="_blank" rel="noreferrer">
          Atelier avancé
        </a>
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
        <Library key={space} items={items} selected={ids} pick={pick} />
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
                    layers={ids.map((id) => ({
                      url: file(id),
                      pose: items.find((it) => it.id === id)?.pose ?? identity,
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
          <h2>Paramètres</h2>
          {x && ids.length === 1 && (
            <>
              <h3>{x.name}</h3>
              <a
                href={"/assistant" + root + "/" + x.id}
                target="_blank"
                rel="noreferrer"
              >
                Contexte IA · lecture seule
              </a>
              {generated(x) && (
                <Fix
                  key={x.id}
                  pose={x.pose ?? identity}
                  save={(values) =>
                    task(async () =>
                      set(await request(root + "/pose/" + x.id, { values })),
                    )
                  }
                />
              )}
              {x.parent && (
                <button
                  onClick={() => pick(items.find((v) => v.id === x.parent)!)}
                >
                  ← Source · {items.find((v) => v.id === x.parent)?.name}
                </button>
              )}
              {x.fov && <p>Champ diagonal · {x.fov}°</p>}
              {x.settings && (
                <p>
                  {x.settings.focal} mm équiv. 35 mm{" "}
                  {x.settings.tool === "crop" && " · " + x.settings.crop + " %"}
                </p>
              )}
              {x.kind === "photo" && (
                <>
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
                  {Array.from(new Set(tools.map(([, v]) => v[0]))).map(
                    (group) => (
                      <details key={group} open={group === "Modifier"}>
                        <summary>{group}</summary>
                        {tools
                          .filter(([, v]) => v[0] === group)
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
                                    onChange={(e) =>
                                      confirmDepth(e.target.checked)
                                    }
                                  />{" "}
                                  Carte de profondeur 8 bits, blanc = 1, noir
                                  ignoré. Échelle relative.
                                </label>
                              )}
                              <button
                                disabled={id === "cloud" && !confirmed}
                                onClick={() => task(() => run(id))}
                              >
                                {title}
                              </button>
                            </div>
                          ))}
                      </details>
                    ),
                  )}
                </>
              )}
              {x.kind === "photo" && bridge && !job && (
                <Generate
                  key={x.id}
                  engines={bridge.engines}
                  run={(moteur, valeurs) =>
                    task(async () => {
                      const r = await request(root + "/generate/" + x.id, {
                        moteur,
                        valeurs,
                        focale: focal,
                      });
                      track(r.nom);
                      note("Calcul · " + r.nom);
                    })
                  }
                />
              )}
              {x.head && (
                <Conversion item={x} run={(v) => collect(x.native!, v)} />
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
              <a href={file(x.id)} download>
                Télécharger {x.kind === "cloud" ? "le PLY" : "le fichier"}
              </a>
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
